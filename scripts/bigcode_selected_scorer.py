"""Selected-program adapter. Execution is Linux Docker only; no dataset loader.

The CLI currently accepts literal synthetic fixtures only. Real-task transport,
selection-seal validation and four-batch aggregation remain a separate gate.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import tempfile
import time
import traceback

from bigcode_synthetic_preflight import require_container, live_group_members


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def infrastructure_ok(result):
    return (result.get("worker_exit_code") == 0
            and not result.get("outer_watchdog_fired", True)
            and not result.get("live_group_after_cleanup", ["missing"])
            and result.get("raw_status") in ("pass", "fail", "timeout")
            and not result.get("observer_error"))


def valid_pass(result):
    c = result.get("suite_counts", {})
    return (infrastructure_ok(result) and result["raw_status"] == "pass"
            and c.get("suite_completed") is True
            and c.get("loaded", 0) > 0
            and c.get("loaded") == c.get("tests_run") == c.get("stopped")
            and all(c.get(k, -1) == 0 for k in
                    ("failures", "errors", "skipped", "expected_failures", "unexpected_successes")))


def candidate_outcome(reference, candidate, generation_complete, selected):
    if not valid_pass(reference):
        return {"outcome": "unknown", "reason": "invalid_reference"}
    if not selected:
        return {"outcome": "failure" if generation_complete else "unknown",
                "reason": "no_selection_complete" if generation_complete else "incomplete_generation"}
    if candidate is None or not infrastructure_ok(candidate):
        return {"outcome": "unknown", "reason": "scorer_infrastructure_or_missing_result"}
    if valid_pass(candidate):
        return {"outcome": "success", "reason": "valid_pass"}
    if candidate["raw_status"] in ("fail", "timeout"):
        return {"outcome": "failure", "reason": "candidate_" + candidate["raw_status"]}
    return {"outcome": "unknown", "reason": "invalid_pass_observation"}


def program_fits(elapsed, budget, completed, maximum):
    # Never shorten the native clock to squeeze one more program into a batch.
    return completed < maximum and elapsed + 262 <= budget


def worker(case, root):
    require_container()
    os.environ.update(TZ="UTC", OMP_NUM_THREADS="1", TF_ENABLE_ONEDNN_OPTS="0", TF_CPP_MIN_LOG_LEVEL="3")
    os.environ.pop("BIGCODEBENCH_TIMEOUT_PER_TASK", None)
    import unittest
    import numpy as np
    import nltk
    from nltk.downloader import Downloader
    import bigcodebench.eval as evaluator
    assert evaluator.TIMEOUT_LIMIT == 240
    random.seed(0)
    np.random.seed(0)
    original_download = nltk.download
    Downloader.DEFAULT_URL = "file:///opt/nltk_data/index.xml"
    nltk.download.__self__.url = Downloader.DEFAULT_URL
    nltk.download.__self__.download_dir = "/opt/nltk_data"
    assert nltk.download is original_download
    counts_path = root / "counts.json"
    original_result, original_run = unittest.TestResult, unittest.TestSuite.run
    observation = {"loaded": None, "stopped": 0, "suite_completed": False}
    depth = 0

    class ObservedResult(original_result):
        def snapshot(self):
            try:
                write_json(counts_path, dict(observation, tests_run=self.testsRun,
                    failures=len(self.failures), errors=len(self.errors), skipped=len(self.skipped),
                    expected_failures=len(self.expectedFailures), unexpected_successes=len(self.unexpectedSuccesses)))
            except BaseException:
                (root / "observer-error.txt").write_text(traceback.format_exc())
                raise

        def startTest(self, test):
            super().startTest(test)
            self.snapshot()

        def stopTest(self, test):
            super().stopTest(test)
            observation["stopped"] += 1
            self.snapshot()

    def observed_run(suite, result, *args, **kwargs):
        nonlocal depth
        top = depth == 0
        if top:
            observation["loaded"] = suite.countTestCases()
            result.snapshot()
        depth += 1
        try:
            value = original_run(suite, result, *args, **kwargs)
            if top:
                observation["suite_completed"] = True
            return value
        finally:
            depth -= 1
            if top:
                result.snapshot()

    unittest.TestResult, unittest.TestSuite.run = ObservedResult, observed_run
    started = time.monotonic()
    try:
        raw, details = evaluator.untrusted_check(case["code"], case["test_code"], case["entry_point"],
            max_as_limit=None, max_data_limit=None, max_stack_limit=None,
            min_time_limit=10, gt_time_limit=60)
    except BaseException:
        raw, details = "wrapper_exception", {"traceback": traceback.format_exc()}
    finally:
        unittest.TestResult, unittest.TestSuite.run = original_result, original_run
    write_json(root / "result.json", {"raw_status": raw, "raw_details": details,
        "worker_wall_seconds": time.monotonic() - started, "native_timeout_seconds": evaluator.TIMEOUT_LIMIT,
        "native_arguments": {"max_as_limit": None, "max_data_limit": None, "max_stack_limit": None,
                             "min_time_limit": 10, "gt_time_limit": 60},
        "environment": {k: os.environ.get(k) for k in
                        ("TZ", "OMP_NUM_THREADS", "TF_ENABLE_ONEDNN_OPTS", "PYTHONHASHSEED")},
        "nltk_original_function_preserved": nltk.download is original_download})


def run_program(code, test_code, entry_point="f"):
    require_container()
    with tempfile.TemporaryDirectory(prefix="selected-score-") as directory:
        root = Path(directory)
        case = {"code": code, "test_code": test_code, "entry_point": entry_point}
        write_json(root / "case.json", case)
        env = dict(os.environ, HOME=directory, XDG_CACHE_HOME=str(root / "cache"),
                   MPLCONFIGDIR=str(root / "mpl"), KERAS_HOME=str(root / "keras"),
                   PYTHONHASHSEED="0", TZ="UTC", OMP_NUM_THREADS="1", TF_ENABLE_ONEDNN_OPTS="0")
        env.pop("BIGCODEBENCH_TIMEOUT_PER_TASK", None)
        started = time.monotonic()
        timed_out = False
        with (root / "stdout.log").open("wb") as out, (root / "stderr.log").open("wb") as err:
            process = subprocess.Popen([sys.executable, __file__, "--worker", str(root)],
                cwd=root, env=env, stdout=out, stderr=err, start_new_session=True)
            try:
                process.wait(timeout=255)
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                before = live_group_members(process.pid)
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)
            after = live_group_members(process.pid)
            for _ in range(50):
                if not after:
                    break
                time.sleep(.02)
                after = live_group_members(process.pid)
        result_path = root / "result.json"
        try:
            result = json.loads(result_path.read_text()) if result_path.exists() else {}
            counts = json.loads((root / "counts.json").read_text()) if (root / "counts.json").exists() else {}
        except (ValueError, OSError):
            result, counts = {"observer_error": "unreadable_worker_artifact"}, {}
        if (root / "observer-error.txt").exists():
            result["observer_error"] = (root / "observer-error.txt").read_text()
        result.update(suite_counts=counts, worker_exit_code=process.returncode,
            outer_watchdog_fired=timed_out, live_group_before_cleanup=before, live_group_after_cleanup=after,
            outer_wall_seconds=time.monotonic()-started,
            code_sha256=hashlib.sha256(code.encode()).hexdigest(), test_code_sha256=hashlib.sha256(test_code.encode()).hexdigest(),
            worker_stdout=(root / "stdout.log").read_text(errors="replace"),
            worker_stderr=(root / "stderr.log").read_text(errors="replace"))
        return result


def run_task(task, evaluate):
    reference = evaluate(task["reference"], task["test_code"])
    programs, outcomes = {"reference": reference}, {}
    for arm, choice in task["arms"].items():
        candidate = None
        if valid_pass(reference) and choice["selected"] is not None:
            candidate = evaluate(choice["selected"], task["test_code"])
            programs[arm] = candidate
        outcomes[arm] = candidate_outcome(reference, candidate, choice["generation_complete"],
                                          choice["selected"] is not None)
    return {"id": task["id"], "programs": programs, "outcomes": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    isolation = require_container()
    if args.worker:
        worker(json.loads((args.worker / "case.json").read_text()), args.worker)
        return
    fixture = json.loads(args.fixtures.read_text())
    assert fixture["scope"] == "literal_synthetic_only" and len(fixture["tasks"]) == 8
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    completed = 0

    def evaluate(code, test):
        nonlocal completed
        if not program_fits(time.monotonic()-started, fixture["driver_seconds"], completed, fixture["max_program_runs"]):
            return {"raw_status": "not_run", "reason": "driver_budget"}
        completed += 1
        return run_program(code, test)

    results = []
    for task in fixture["tasks"]:
        result = run_task(task, evaluate)
        result["expected"] = task["expected"]
        result["contract_passed"] = ({k: v["outcome"] for k,v in result["outcomes"].items()} == task["expected"]
            and valid_pass(result["programs"]["reference"]) == task["expected_reference_valid"]
            and all(infrastructure_ok(v) for v in result["programs"].values()))
        results.append(result)
        with (args.output / "task-results.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result) + "\n")
        print(task["id"], result["contract_passed"], flush=True)
    summary = {"scope": fixture["scope"], "isolation": isolation, "python": sys.version,
        "driver_seconds": time.monotonic()-started, "program_runs": completed,
        "passed": sum(r["contract_passed"] for r in results), "total": len(results),
        "model_calls": 0, "output_tokens": 0, "gpu_seconds": 0, "paid_api_gpu_cost": 0,
        "fixture_sha256": hashlib.sha256(args.fixtures.read_bytes()).hexdigest(),
        "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "routes": Path("/proc/net/route").read_text(),
        "limitation": "Synthetic adapter contracts only. No real-task transport/seal gate or hidden labels; not an accuracy result."}
    write_json(args.output / "summary.json", summary)
    for filename in ("pip-freeze.txt", "pin-audit.json", "pip-install-report.json"):
        (args.output / filename).write_bytes((Path("/app") / filename).read_bytes())
    if summary["passed"] != summary["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
