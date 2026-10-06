"""Synthetic-only diagnostic of the pinned BigCodeBench evaluator, inside Docker.

No dataset loading, generation, accuracy estimation, or benchmark scoring. The
vendored source is unmodified. The timeout constant and TestResult observer are
explicit diagnostic runtime overrides, not a canonical benchmark configuration.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def diagnose(raw, details, counts):
    """Diagnostic labels; never replace or misrepresent the official raw status."""
    text = "\n".join(str(v) for v in details.values())
    if raw == "wrapper_exception":
        return "wrapper_error"
    if raw == "timeout" or "Timed out!" in text or "TimeoutException" in text:
        return "timeout"
    if "SyntaxError" in text or (raw == "fail" and "invalid syntax" in text):
        return "syntax_error"
    if "ModuleNotFoundError" in text or "No module named" in text or "ImportError" in text:
        return "import_error"
    if raw == "pass":
        if counts.get("tests_run", 0) == 0:
            return "invalid_empty_suite"
        if counts.get("skipped", 0) == counts["tests_run"]:
            return "invalid_all_skipped"
        return "valid_pass"
    if counts.get("errors", 0):
        return "runtime_error"
    if counts.get("failures", 0):
        return "assertion_failure"
    return "runtime_error"


def require_container():
    if platform.system() != "Linux" or not Path("/.dockerenv").is_file():
        raise RuntimeError("Synthetic candidate execution requires the frozen Linux Docker workflow")
    if os.getuid() == 0:
        raise RuntimeError("Refusing root execution")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    if int(status["CapEff"].strip(), 16) or status["NoNewPrivs"].strip() != "1":
        raise RuntimeError("Expected cap-drop ALL and no-new-privileges")
    return {"uid": os.getuid(), "cap_effective": status["CapEff"].strip(), "no_new_privileges": status["NoNewPrivs"].strip()}


def observed_counts_path():
    return Path(os.environ["SYNTHETIC_COUNTS_PATH"])


def live_group_members(group_id):
    members = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
            fields = stat[stat.rfind(")") + 2:].split()
            if int(fields[2]) == group_id and fields[0] != "Z":
                members.append({"pid": int(entry.name), "ppid": int(fields[1]),
                                "state": fields[0], "name": stat[stat.find("(") + 1:stat.rfind(")")]})
        except (FileNotFoundError, ProcessLookupError):
            pass
    return sorted(members, key=lambda row: row["pid"])


def worker(case):
    require_container()
    import unittest
    import bigcodebench.eval as evaluator

    # Shortens this synthetic preflight only. Native default is 240 seconds;
    # upstream adds 1 second for the signal and another 1 for its process join.
    native_timeout = evaluator.TIMEOUT_LIMIT
    evaluator.TIMEOUT_LIMIT = 1.0
    original_result = unittest.TestResult

    class ObservedResult(original_result):
        def snapshot(self):
            write_json(observed_counts_path(), {"tests_run": self.testsRun, "failures": len(self.failures),
                       "errors": len(self.errors), "skipped": len(self.skipped),
                       "expected_failures": len(self.expectedFailures), "unexpected_successes": len(self.unexpectedSuccesses)})

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.snapshot()

        def startTest(self, test):
            super().startTest(test)
            self.snapshot()

        def stopTest(self, test):
            super().stopTest(test)
            self.snapshot()

    unittest.TestResult = ObservedResult
    start = time.monotonic()
    try:
        raw, details = evaluator.untrusted_check(
            code=case["code"], test_code=case["test_code"], entry_point="f",
            max_as_limit=2048, max_data_limit=2048, max_stack_limit=64,
            min_time_limit=0.1, gt_time_limit=0.1)
    except BaseException as exc:
        raw, details = "wrapper_exception", {"ALL": type(exc).__name__ + ": " + str(exc), "traceback": traceback.format_exc()}
    finally:
        unittest.TestResult = original_result
    result = {"raw_status": raw, "raw_details": details, "worker_wall_seconds": time.monotonic() - start,
              "native_timeout_constant_seconds": native_timeout, "diagnostic_timeout_constant_seconds": evaluator.TIMEOUT_LIMIT}
    # The upstream ALL field drops the exception class for compile errors.
    # Preserve it unchanged and record an independent in-container parse check.
    try:
        ast.parse(case["code"] + "\n" + case["test_code"])
        result["source_syntax_error"] = None
    except SyntaxError as exc:
        result["source_syntax_error"] = str(exc)
    write_json(os.environ["SYNTHETIC_RESULT_PATH"], result)


def run_case(case):
    with tempfile.TemporaryDirectory(prefix="bigcode-case-") as directory:
        base = Path(directory)
        case_path = base / "case.json"
        counts_path, result_path = base / "counts.json", base / "result.json"
        write_json(case_path, case)
        env = dict(os.environ, HOME=str(base), XDG_CACHE_HOME=str(base / "cache"),
                   MPLCONFIGDIR=str(base / "mpl"), SYNTHETIC_COUNTS_PATH=str(counts_path),
                   SYNTHETIC_RESULT_PATH=str(result_path))
        env.pop("BIGCODEBENCH_TIMEOUT_PER_TASK", None)
        start = time.monotonic()
        timed_out = False
        # Capture controlled fixture logs to bounded tmpfs files: waiting for
        # PIPE EOF can hang after worker exit if an orphan inherits the pipe.
        with (base / "stdout.log").open("wb") as out, (base / "stderr.log").open("wb") as err:
            proc = subprocess.Popen([sys.executable, __file__, "--worker-case", str(case_path)],
                                    stdout=out, stderr=err, cwd=directory, env=env, start_new_session=True)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                before_cleanup = live_group_members(proc.pid)
                # This exact worker group belongs to this case. Docker remains
                # the final boundary for subprocesses creating new sessions.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait(timeout=5)
            after_cleanup = live_group_members(proc.pid)
            for _ in range(50):
                if not after_cleanup:
                    break
                time.sleep(0.02)
                after_cleanup = live_group_members(proc.pid)
        stdout = (base / "stdout.log").read_text(errors="replace")
        stderr = (base / "stderr.log").read_text(errors="replace")
        counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
        result = json.loads(result_path.read_text()) if result_path.exists() else {
            "raw_status": "wrapper_exception", "raw_details": {"ALL": "outer_watchdog_timeout" if timed_out else "worker_produced_no_result"}}
        result.update(case_id=case["id"], suite_counts=counts, outer_wall_seconds=time.monotonic() - start,
                      worker_exit_code=proc.returncode, outer_watchdog_fired=timed_out,
                      live_group_before_cleanup=before_cleanup, live_group_after_cleanup=after_cleanup,
                      worker_stdout=stdout, worker_stderr=stderr,
                      code_sha256=hashlib.sha256(case["code"].encode()).hexdigest(),
                      test_code_sha256=hashlib.sha256(case["test_code"].encode()).hexdigest())
        result["diagnostic"] = diagnose(result["raw_status"], result["raw_details"], counts)
        if result["raw_status"] == "fail" and result.get("source_syntax_error"):
            result["diagnostic"] = "syntax_error"
        result["expected_raw"], result["expected_diagnostic"] = case["expected_raw"], case["expected_diagnostic"]
        result["contract_passed"] = (result["raw_status"] == case["expected_raw"]
                                      and result["diagnostic"] == case["expected_diagnostic"]
                                      and proc.returncode == 0 and not timed_out and not after_cleanup)
        return result


def timeout_environment_probe():
    import bigcodebench.eval as evaluator
    os.environ["BIGCODEBENCH_TIMEOUT_PER_TASK"] = "1"
    try:
        evaluator.untrusted_check("def f(): return 1", "", "f", 2048, 2048, 64, 0.1, 0.1)
        return {"exception_type": None, "contract_passed": False}
    except TypeError as exc:
        return {"exception_type": "TypeError", "message": str(exc), "contract_passed": True}
    finally:
        del os.environ["BIGCODEBENCH_TIMEOUT_PER_TASK"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--worker-case", type=Path)
    args = parser.parse_args()
    isolation = require_container()
    if args.worker_case:
        worker(json.loads(args.worker_case.read_text()))
        return
    if not args.fixtures or not args.output:
        parser.error("--fixtures and --output required")
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ.update(HOME="/tmp/preflight-home", XDG_CACHE_HOME="/tmp/preflight-cache", MPLCONFIGDIR="/tmp/preflight-mpl")
    fixture_hash = sha256(args.fixtures)
    fixtures = json.loads(args.fixtures.read_text())
    cases = fixtures["cases"]
    assert 1 <= len(cases) <= 16 and len({c["id"] for c in cases}) == len(cases)
    for filename in ("pip-bootstrap.txt", "pip-install-report.json", "pip-freeze.txt", "pip-check.txt"):
        shutil.copyfile(Path("/app") / filename, args.output / filename)
    env_info = {"python": sys.version, "platform": platform.platform(), "isolation": isolation,
                "fixtures_sha256": fixture_hash, "driver_sha256": sha256(__file__),
                "routes": Path("/proc/net/route").read_text(),
                "runtime_overrides": {"TIMEOUT_LIMIT": 1.0, "unittest.TestResult": "subclass recording counts; base callbacks unchanged"},
                "scope": "synthetic only; not the full benchmark environment or a model evaluation"}
    write_json(args.output / "environment.json", env_info)
    results = []
    start = time.monotonic()
    for case in cases:
        result = run_case(case)
        results.append(result)
        with (args.output / "fixture-results.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")
        print(case["id"], result["raw_status"], result["diagnostic"], result["contract_passed"], flush=True)
    env_probe = timeout_environment_probe()
    summary = {"schema_version": 1, "status": "complete", "synthetic_cases": len(results),
               "contracts_passed": sum(r["contract_passed"] for r in results),
               "failed_contracts": [r["case_id"] for r in results if not r["contract_passed"]],
               "timeout_environment_probe": env_probe, "fixtures_unchanged": sha256(args.fixtures) == fixture_hash,
               "fixture_wall_seconds": time.monotonic() - start, "model_calls": 0, "model_tokens": 0,
               "benchmark_tasks_read": 0, "gpu_seconds": 0, "paid_api_cost": 0,
               "cost_caveat": "GitHub runner/build duration recorded separately; no claim that hosted runner billing is zero",
               "scope": "engineering fixture contracts, not accuracy or external replication"}
    write_json(args.output / "summary.json", summary)
    if summary["failed_contracts"] or not env_probe["contract_passed"] or not summary["fixtures_unchanged"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
