"""Complete-pool scoring for bigcode-iid-pool-20261018.

export    After the generation seal is committed: pack eight six-task payloads
          from the parent's already-projected development cache. JSON only.
validate  Seal, release, enrollment and payload hashes. Runs on the host and as
          the first workflow step; no hidden content beyond the bound cache.
run       Restricted Docker only: one batch, reference and selected candidates
          first, then the rest of the pool, one attempt, no retries.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src").exists():
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
import bigcode_selected_scorer as base  # noqa: E402
from bigcode_transport import digest  # noqa: E402
from verifier_study.iid_pool_scoring import (BATCHES, DRIVER_SECONDS, INVALID_REFERENCE, MAX_PROGRAM_RUNS,  # noqa: E402
                                             SELECTORS, ORACLE, TASKS_PER_BATCH, batches, schedule, task_outcomes)

WORKFLOW = "iid-pool-score.yml"
RELEASE = "configs/iid-pool-scoring-release.json"
PARENT_SCORES = "runs/bigcode-answer-budget-20261015/score-inputs"
# The release names the run it scores and that run's generator config (inside Docker there is no
# release file: `run` only needs the payloads).
_RELEASE = json.loads((ROOT / RELEASE).read_text(encoding="utf-8")) if (ROOT / RELEASE).exists() else {}
RUN = _RELEASE.get("run_id", "bigcode-iid-pool-20261018")
CONFIG = _RELEASE.get("config", "configs/iid-pool-development.json")
REQUIRED_SOURCES = {
    "scripts/iid_pool.py", "scripts/iid_pool_score.py", "scripts/keep_awake.py", "scripts/launch_bounded.py",
    "src/verifier_study/iid_pool.py", "src/verifier_study/iid_pool_scoring.py",
    "src/verifier_study/bigcode_budget.py", "src/verifier_study/bigcode_scoring.py",
    "src/verifier_study/journal.py", "src/verifier_study/bounded_session.py",
    "configs/iid-pool-development.json", CONFIG,
    "scripts/bigcode_transport.py", "scripts/bigcode_scoring_runtime.py",
    "scripts/bigcode_selected_scorer.py", "scripts/bigcode_synthetic_preflight.py",
    "scripts/answer_budget_real_score.py", "configs/answer-budget-scoring-release.json",
    "tests/test_iid_pool.py", "tests/test_iid_pool_scoring.py",
    "docker/iid-pool/Dockerfile", ".github/workflows/iid-pool-score.yml",
    "runs/bigcode-iid-pool-20261018/experiment-card.md", "runs/%s/experiment-card.md" % RUN,
}
SEALED = ("plan.json", "inputs.json", "cached-pool.json", "method-review.json", "generations.jsonl",
          "sessions.jsonl", "selected-decisions.json", "pool-manifest.json", "decision-freeze.json")
LIVE = ("execution.lock", "session-active.json", "active-call.json", "failure.json")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def committed(root, name):
    raw = subprocess.check_output(["git", "-c", "safe.directory=" + Path(root).as_posix(), "show", "HEAD:" + name], cwd=root)
    if hashlib.sha256(raw).hexdigest() != sha(Path(root) / name):
        raise ValueError("uncommitted_freeze:" + name)


def _lines(path):
    path = Path(path)
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x] if path.exists() else []


def verify_generation(root=ROOT, require_committed=False, out=None, config=None):
    """Hash and replay audit of a normally sealed generation; no tokenizer, no hidden data.

    An interrupted run (no seal, or a failure record) is refused here and needs
    the separately reviewed recovery path in skills/interruption-recovery. A
    continuation run's frozen prior rows are verified and replayed with its own.
    """
    import iid_pool as gen
    from verifier_study.iid_pool import decisions, pool_manifest
    gen.configure(config or CONFIG, Path(root))
    out = Path(out or Path(root) / "runs" / gen.CFG["run_id"])
    if not (out / "decision-freeze.json").exists():
        raise ValueError("generation_not_sealed")
    for name in LIVE:
        if (out / name).exists():
            raise ValueError("live_or_failed_generation:" + name)
    plan, inputs, cached = gen.verified(require_committed, Path(root), out)
    prior = gen.prior_rows(out)
    seal = json.loads((out / "decision-freeze.json").read_text(encoding="utf-8"))
    rows = _lines(out / "generations.jsonl")
    if seal["status"] not in ("complete", "time_budget_exhausted") or seal["hidden_labels_read"] is not False:
        raise ValueError("seal_status")
    expected = {"plan_sha256": sha(out / "plan.json"), "cached_sha256": plan["cached_sha256"],
                "prior_sha256": plan.get("prior_sha256"), "prior_calls": len(prior),
                "decisions_sha256": sha(out / "selected-decisions.json"),
                "pool_manifest_sha256": sha(out / "pool-manifest.json"),
                "generation_sha256": sha(out / "generations.jsonl") if rows else None,
                "new_calls": len(rows), "new_output_tokens": sum(r["output_tokens"] for r in rows)}
    if any(seal.get(k) != v for k, v in expected.items()):
        raise ValueError("seal_binding_changed")
    chosen = json.loads((out / "selected-decisions.json").read_text(encoding="utf-8"))
    manifest = json.loads((out / "pool-manifest.json").read_text(encoding="utf-8"))
    ids = plan["task_ids"]
    everything = prior + rows
    if chosen != decisions(gen.CFG, ids, cached, everything) or manifest != pool_manifest(gen.CFG, ids, cached, everything):
        raise ValueError("decision_replay_mismatch")
    sessions = _lines(out / "sessions.jsonl")
    if len(sessions) != 1 or sessions[0]["status"] != seal["status"]:
        raise ValueError("session_record")
    sealed = SEALED + (("prior-pool.json",) if prior else ())
    bindings = {"runs/%s/%s" % (plan["run_id"], n): sha(out / n) for n in sealed}
    if require_committed:
        for name in bindings:
            committed(root, name)
    return {"plan": plan, "inputs": {i["task_id"]: i for i in inputs}, "decisions": chosen, "manifest": manifest,
            "seal": seal, "session": sessions[0], "bindings": bindings}


def verify_release(root=ROOT):
    root = Path(root)
    release = json.loads((root / RELEASE).read_text(encoding="utf-8"))
    if release["status"] != "iid_pool_scoring_ready":
        raise ValueError("release_closed")
    if not REQUIRED_SOURCES.issubset(release["source_sha256"]):
        raise ValueError("missing_scorer_source_bindings")
    for group in ("source_sha256", "parent_cache_sha256", "anchor_bindings_sha256"):
        for name, expected in release[group].items():
            if sha(root / name) != expected:
                raise ValueError("bound_file_changed:" + name)
    if set(release["parent_cache_sha256"]) != {PARENT_SCORES + "/" + n for n in (
            "manifest.json", "enrollment.json", "batch-0.json", "batch-1.json", "batch-2.json", "batch-3.json")}:
        raise ValueError("parent_cache_binding_keys")
    summary = root / release["reused_integration_summary"]
    if sha(summary) != release["reused_integration_summary_sha256"] or json.loads(summary.read_text())["passed"] is not True:
        raise ValueError("existing_integration_not_verified")
    if json.loads((root / "runs/bigcode-answer-budget-20261015/result-audit.json").read_text())["passed"] is not True:
        raise ValueError("cached_anchor_audit_failed")
    return release


def expected_enrollment(verified, release):
    entry = {t: verified["inputs"][t]["entry_point"] for t in verified["plan"]["task_ids"]}
    return {"scope": "visible_pool_candidates_only", "generation_bindings": verified["bindings"],
            "anchor_bindings": release["anchor_bindings_sha256"],
            "batches": batches(verified["plan"]["task_ids"], entry, verified["decisions"], verified["manifest"])}


def export(root=ROOT):
    verified = verify_generation(root, require_committed=True)
    release = verify_release(root)
    committed(root, RELEASE)
    for group in ("source_sha256", "parent_cache_sha256", "anchor_bindings_sha256"):
        for name in release[group]:
            committed(root, name)
    run = Path(root) / "runs" / RUN
    target = run / "score-inputs"
    if target.exists():
        raise ValueError("payload_directory_exists_no_automatic_retry")
    with (run / "cached-hidden-export-started.json").open("x", encoding="utf-8") as stream:
        json.dump({"task_ids": verified["plan"]["task_ids"], "source": "sealed parent development payloads",
                   "raw_dataset_access": False, "final_rows_returned": 0, "automatic_retries": 0}, stream)
    from answer_budget_real_score import load_batch as load_parent, validate as validate_parent
    if validate_parent(root)["source_sha256"] != release["dataset_source_sha256"]:
        raise ValueError("parent_dataset_identity_changed")
    hidden = []
    for index in range(4):
        hidden.extend(load_parent(Path(root) / PARENT_SCORES, index)[1])
    if [r["task_id"] for r in hidden] != verified["plan"]["task_ids"]:
        raise ValueError("parent_development_order_changed")
    return write_payloads(target, expected_enrollment(verified, release), hidden, release)


def write_payloads(target, enrollment, hidden, release):
    """Pack each six-task batch with its hidden rows; the dispatch intent allows one dispatch."""
    target = Path(target)
    target.mkdir()
    manifest = {"enrollment_sha256": digest(enrollment), "payload_sha256": {}, "logical_task_count": 48,
                "final_rows_returned": 0, "source_sha256": release["dataset_source_sha256"],
                "parent_cache_sha256": release["parent_cache_sha256"],
                "read_boundary": "Only previously projected, hash-bound 48-development cache; no raw dataset access"}
    write = lambda path, value: path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")
    write(target / "enrollment.json", enrollment)
    for batch in enrollment["batches"]:
        index = batch["batch_index"]
        rows = hidden[index * TASKS_PER_BATCH:(index + 1) * TASKS_PER_BATCH]
        if [r["task_id"] for r in rows] != [t["task_id"] for t in batch["tasks"]]:
            raise ValueError("batch_task_mismatch")
        if any(set(r) != {"task_id", "code_prompt", "canonical_solution", "test_code"} for r in rows):
            raise ValueError("hidden_fields")
        payload = {"schema_version": 1, "enrollment_sha256": digest(enrollment), "batch": batch, "hidden_rows": rows}
        path = target / ("batch-%d.json" % index)
        write(path, payload)
        manifest["payload_sha256"][str(index)] = {"canonical": digest(payload), "file": sha(path)}
    write(target / "manifest.json", manifest)
    write(target.parent / "scoring-dispatch-intent.json", {"workflow": WORKFLOW, "max_dispatches": 1,
                                                  "batches": list(range(BATCHES)), "automatic_retries": 0})
    return manifest


def load_batch(folder, index):
    if index not in range(BATCHES):
        raise ValueError("invalid_batch")
    folder = Path(folder)
    enrollment = json.loads((folder / "enrollment.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["logical_task_count"] != 48 or manifest["final_rows_returned"] != 0
            or digest(enrollment) != manifest["enrollment_sha256"]):
        raise ValueError("invalid_manifest")
    payload = json.loads((folder / ("batch-%d.json" % index)).read_text(encoding="utf-8"))
    if digest(payload) != manifest["payload_sha256"][str(index)]["canonical"]:
        raise ValueError("payload_hash_mismatch")
    if payload["schema_version"] != 1 or payload["enrollment_sha256"] != digest(enrollment):
        raise ValueError("enrollment_hash_mismatch")
    batch = payload["batch"]
    if batch != enrollment["batches"][index] or batch["batch_index"] != index:
        raise ValueError("selected_answer_changed")
    if [r["task_id"] for r in payload["hidden_rows"]] != [t["task_id"] for t in batch["tasks"]]:
        raise ValueError("hidden_order_mismatch")
    if (batch["driver_seconds"] != DRIVER_SECONDS or batch["max_program_runs"] != MAX_PROGRAM_RUNS
            or batch["max_attempts"] != 1 or len(batch["tasks"]) != TASKS_PER_BATCH):
        raise ValueError("fixed_batch_limits_required")
    return batch, payload["hidden_rows"]


def validate(root=ROOT):
    root = Path(root).resolve()
    verified = verify_generation(root)  # No payload access before the seal checks.
    release = verify_release(root)
    folder = root / "runs" / RUN / "score-inputs"
    enrollment = json.loads((folder / "enrollment.json").read_text(encoding="utf-8"))
    if enrollment != expected_enrollment(verified, release):
        raise ValueError("enrollment_changed")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["parent_cache_sha256"] != release["parent_cache_sha256"]
            or manifest["source_sha256"] != release["dataset_source_sha256"]):
        raise ValueError("source_identity_changed")
    for index in range(BATCHES):
        if sha(folder / ("batch-%d.json" % index)) != manifest["payload_sha256"][str(index)]["file"]:
            raise ValueError("payload_file_changed")
        load_batch(folder, index)
    anchors = json.loads((root / "runs/bigcode-answer-budget-20261015/development-task-matrix.json").read_text())
    if [r["task_id"] for r in anchors] != verified["plan"]["task_ids"]:
        raise ValueError("anchor_task_order")
    return manifest


def durable(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def score_batch(batch, hidden_rows, output, evaluate=None, clock=time.monotonic):
    base.require_container()
    if evaluate is None:
        from bigcode_scoring_runtime import run_program as evaluate
    tasks = batch["tasks"]
    if (len(tasks) != TASKS_PER_BATCH or batch["driver_seconds"] != DRIVER_SECONDS
            or batch["max_program_runs"] != MAX_PROGRAM_RUNS or batch["max_attempts"] != 1):
        raise ValueError("fixed_batch_limits_required")
    hidden = {r["task_id"]: r for r in hidden_rows}
    if [r["task_id"] for r in hidden_rows] != [t["task_id"] for t in tasks]:
        raise ValueError("bundle_task_mismatch")
    for row in hidden_rows:
        if set(row) != {"task_id", "code_prompt", "canonical_solution", "test_code"} or any(not isinstance(v, str) for v in row.values()):
            raise ValueError("unexpected_bundle_fields")
    bytask = {t["task_id"]: t for t in tasks}
    for task in tasks:
        if task.get("preserve_invalid_reference") is not (task["task_id"] == INVALID_REFERENCE):
            raise ValueError("cached_reference_policy_changed")
        for c in task["candidates"]:
            if c["code_sha256"] != hashlib.sha256(c["code"].encode()).hexdigest():
                raise ValueError("candidate_code_binding")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    durable(output / "started.json", {"batch_index": batch["batch_index"], "task_ids": list(bytask), "max_attempts": 1})
    started, count = clock(), 0
    programs = {t: {} for t in bytask}  # task -> 'reference' or code_sha256 -> raw result

    def execute(tid, key, code):
        nonlocal count
        if not base.program_fits(clock() - started, DRIVER_SECONDS, count, MAX_PROGRAM_RUNS):
            return {"raw_status": "not_run", "reason": "full_program_budget_unavailable"}
        count += 1
        h = hidden[tid]
        record = {"task_id": tid, "program": key, "program_index": count,
                  "code_sha256": hashlib.sha256(code.encode()).hexdigest(),
                  "test_code_sha256": hashlib.sha256(h["test_code"].encode()).hexdigest()}
        durable(output / "active-program.json", record)
        tick = clock()
        try:
            result = evaluate(code, h["test_code"], bytask[tid]["entry_point"])
        except Exception as exc:
            result = {"raw_status": "wrapper_exception", "error_type": type(exc).__name__}
        result = dict(result, **record, driver_program_seconds=clock() - tick)
        durable(output / ("program-%03d.json" % count), result)
        (output / "active-program.json").unlink()
        return result

    for tid, key in schedule(batch):
        task, h = bytask[tid], hidden[tid]
        if key == "reference":
            programs[tid]["reference"] = (
                {"raw_status": "cached_invalid_reference", "reason": "preserved_parent_invalid_reference_no_retry"}
                if task["preserve_invalid_reference"] else execute(tid, "reference", h["code_prompt"] + h["canonical_solution"]))
        elif base.valid_pass(programs[tid]["reference"]):
            code = next(c["code"] for c in task["candidates"] if c["code_sha256"] == key)
            programs[tid][key] = execute(tid, key, code)
    results = []
    for task in tasks:
        tid = task["task_id"]
        reference = programs[tid]["reference"]
        states = {}
        for c in task["candidates"]:
            states[c["code_sha256"]] = base.candidate_outcome(reference, programs[tid].get(c["code_sha256"]), True, True)["outcome"]
        outcomes = task_outcomes(task, base.valid_pass(reference), states)
        result = {"task_id": tid, "reference": reference, "candidate_states": states, "outcomes": outcomes,
                  "programs_run": sum(1 for v in programs[tid].values() if "program_index" in v)}
        with (output / "task-results.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        results.append(result)
    summary = {"batch_index": batch["batch_index"], "task_count": len(tasks), "program_runs": count,
               "driver_seconds": clock() - started, "max_attempts": 1}
    durable(output / "summary.json", summary)
    return results, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["export", "validate", "run"])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--batch", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.mode == "export":
        manifest = export(args.root)
        print(json.dumps({"payloads": len(manifest["payload_sha256"]), "enrollment_sha256": manifest["enrollment_sha256"]}))
        return
    if args.mode == "validate":
        if os.environ.get("GITHUB_ACTIONS") == "true":
            if os.environ.get("GITHUB_RUN_ATTEMPT") != "1" or os.environ.get("GITHUB_RUN_NUMBER") != "1":
                raise ValueError("no_scoring_retries_or_second_dispatch")
            intent = json.loads((args.root / "runs" / RUN / "scoring-dispatch-intent.json").read_text())
            if intent["workflow"] != WORKFLOW or intent["max_dispatches"] != 1 or intent["batches"] != list(range(BATCHES)):
                raise ValueError("invalid_dispatch_intent")
        validate(args.root)
        print("Generation seal, release and eight pool payloads verified")
        return
    from bigcode_synthetic_preflight import require_container
    isolation = require_container()  # Refuse host execution before reading payloads.
    batch, hidden = load_batch(args.inputs, args.batch)
    args.output.mkdir(parents=True, exist_ok=True)
    durable(args.output / "runtime.json", {"batch_index": args.batch, "isolation": isolation, "max_attempts": 1,
                                           "driver_seconds": DRIVER_SECONDS, "max_program_runs": MAX_PROGRAM_RUNS})
    for name in ("pip-freeze.txt", "pin-audit.json"):
        (args.output / name).write_bytes((Path("/app") / name).read_bytes())
    signal.alarm(DRIVER_SECONDS)
    _, summary = score_batch(batch, hidden, args.output / "scores")
    signal.alarm(0)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
