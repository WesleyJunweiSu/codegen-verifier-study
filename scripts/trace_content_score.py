"""Validate sealed three-arm transport; run programs only in restricted Docker."""
import argparse
import hashlib
import time
import bigcode_selected_scorer as base
from bigcode_scoring_runtime import run_program
import json
import os
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src").exists():
    sys.path.insert(0, str(ROOT / "src"))
from bigcode_transport import digest, unpack
from verifier_study.trace_content_scoring import batches
from verifier_study.bigcode_scoring import sha

RUN = "bigcode-trace-content-20261017"
WORKFLOW = "trace-content-score.yml"
REQUIRED_SOURCES = {
    "scripts/trace_content.py", "scripts/trace_content_score.py",
    "scripts/prepare_trace_content_scores.py",
    "src/verifier_study/trace_content_scoring.py", "src/verifier_study/trace_content.py",
    "src/verifier_study/bigcode_budget.py", "src/verifier_study/bigcode_scoring.py",
    "scripts/bigcode_real_score.py", "scripts/bigcode_score_batch.py",
    "scripts/bigcode_transport.py", "scripts/bigcode_scoring_runtime.py",
    "scripts/bigcode_selected_scorer.py", "scripts/bigcode_synthetic_preflight.py",
    "tests/test_trace_content_scoring.py", "docker/trace-content/Dockerfile",
    ".github/workflows/trace-content-score.yml", "configs/trace-content-development.json",
    "configs/bigcode-scoring-release.json", "configs/answer-budget-scoring-release.json",
    "scripts/analyze_trace_content.py", "scripts/analyze_answer_budget.py",
    "scripts/finish_trace_content.py", "tests/test_finish_trace_content.py",
    "runs/bigcode-trace-content-20261017/experiment-card.md",
    "scripts/trace_content_recovery.py", "scripts/run_state.py",
    "src/verifier_study/journal.py", "tests/test_trace_content_recovery.py",
}


def verify_generation(root, require_committed=False):
    """JSON/hash-only generation audit; refuses unsealed or live work.

    Accepts either the original normal seal (trace_content.audit_seal) or the
    separately reviewed interrupted partial seal under recovery-01/. The result
    always carries 'seal', 'session' and 'mode' for scoring and analysis.
    """
    from trace_content import OUT, audit_seal
    if Path(root).resolve() != ROOT.resolve():
        raise ValueError("unexpected_repository_root")
    try:
        verified = audit_seal(require_committed=require_committed)
    except ValueError as exc:
        if str(exc) != "generation_not_sealed":
            raise
        from trace_content_recovery import audit_interrupted_seal
        return audit_interrupted_seal(require_committed=require_committed)
    sessions = [json.loads(line) for line in (OUT / "sessions.jsonl").read_text(encoding="utf-8").splitlines() if line]
    return dict(verified, seal=json.loads((OUT / "decision-freeze.json").read_text(encoding="utf-8")),
                session=sessions[0], mode="sealed", tokenizer_replay_verified=True)


def verify_release(root):
    root = Path(root)
    release = json.loads((root / "configs/trace-content-scoring-release.json").read_text())
    if release["status"] != "trace_content_scoring_ready":
        raise ValueError("release_closed")
    if not REQUIRED_SOURCES.issubset(release["source_sha256"]):
        raise ValueError("missing_scorer_source_bindings")
    for name, expected in release["source_sha256"].items():
        if sha(root / name) != expected:
            raise ValueError("source_changed:" + name)
    summary = root / release["reused_integration_summary"]
    if (sha(summary) != release["reused_integration_summary_sha256"]
            or json.loads(summary.read_text())["passed"] is not True):
        raise ValueError("existing_integration_not_verified")
    required = {"runs/bigcode-answer-budget-20261015/score-inputs/" + name
                for name in ("manifest.json", "enrollment.json", "batch-0.json",
                             "batch-1.json", "batch-2.json", "batch-3.json")}
    if set(release["parent_cache_sha256"]) != required:
        raise ValueError("parent_cache_binding_keys")
    for name, expected in release["parent_cache_sha256"].items():
        if sha(root / name) != expected:
            raise ValueError("parent_cache_changed:" + name)
    expected_anchors = {"runs/bigcode-answer-budget-20261015/" + name for name in (
        "development-task-matrix.json", "development-analysis.json", "result-audit.json",
        "scoring-cost.json", "generation-summary.json")}
    if set(release["anchor_bindings_sha256"]) != expected_anchors:
        raise ValueError("anchor_binding_keys")
    for name, expected in release["anchor_bindings_sha256"].items():
        if sha(root / name) != expected:
            raise ValueError("cached_anchor_changed:" + name)
    if json.loads((root / "runs/bigcode-answer-budget-20261015/result-audit.json").read_text())["passed"] is not True:
        raise ValueError("cached_anchor_audit_failed")
    return release


def load_batch(folder, index):
    if index not in range(4):
        raise ValueError("invalid_batch")
    folder = Path(folder)
    enrollment = json.loads((folder / "enrollment.json").read_text())
    manifest = json.loads((folder / "manifest.json").read_text())
    if (manifest["logical_task_count"] != 48 or manifest["final_rows_returned"] != 0
            or digest(enrollment) != manifest["enrollment_sha256"]):
        raise ValueError("invalid_manifest")
    payload = json.loads((folder / ("batch-%d.json" % index)).read_text())
    if payload["batch"]["batch_index"] != index:
        raise ValueError("batch_index_changed")
    batch, hidden = unpack(payload, manifest["payload_sha256"][str(index)]["canonical"], enrollment)
    if (batch["driver_seconds"] != 2400 or batch["max_program_runs"] != 36
            or batch["max_attempts"] != 1):
        raise ValueError("fixed_batch_limits_required")
    if any(t.get("preserve_invalid_reference") is not (t["task_id"] == "BigCodeBench/657") for t in batch["tasks"]):
        raise ValueError("cached_reference_policy_changed")
    return batch, hidden


def validate(root):
    root = Path(root).resolve()
    verified = verify_generation(root)  # No hidden cache/payload access before seal.
    release = verify_release(root)
    folder = root / "runs" / RUN / "score-inputs"
    enrollment = json.loads((folder / "enrollment.json").read_text())
    expected = {"scope": "visible_selected_answers_only",
                "generation_bindings": verified["bindings"], "anchor_bindings": release["anchor_bindings_sha256"], "batches": batches(verified)}
    if enrollment != expected:
        raise ValueError("enrollment_changed")
    manifest = json.loads((folder / "manifest.json").read_text())
    if (manifest["parent_cache_sha256"] != release["parent_cache_sha256"]
            or manifest["source_sha256"] != release["dataset_source_sha256"]):
        raise ValueError("source_identity_changed")
    for index in range(4):
        if sha(folder / ("batch-%d.json" % index)) != manifest["payload_sha256"][str(index)]["file"]:
            raise ValueError("payload_file_changed")
        load_batch(folder, index)
    anchors = json.loads((root / "runs/bigcode-answer-budget-20261015/development-task-matrix.json").read_text())
    if [r["task_id"] for r in anchors] != verified["plan"]["task_ids"]:
        raise ValueError("anchor_task_order")
    choices = {(d["task_id"], d["arm"]): d for d in verified["decisions"]}
    for row in anchors:
        old, choice = row["arms"]["reserved"], choices[row["task_id"], "saved_prefix"]
        if old["selected"] != (choice["code"] is not None) or old["generation_complete"] != choice["generation_complete"]:
            raise ValueError("anchor_generation_changed")
    return manifest


def durable(path,value):
    with Path(path).open("x",encoding="utf-8") as stream:
        json.dump(value,stream,ensure_ascii=False);stream.write("\n");stream.flush();os.fsync(stream.fileno())


def score_batch(batch, hidden_rows, output, evaluate=run_program, clock=time.monotonic):
    base.require_container()
    tasks=batch["tasks"]
    if (len(tasks)!=12 or batch["driver_seconds"]!=2400 or batch["max_program_runs"]!=36
            or batch["max_attempts"]!=1 or batch["batch_index"] not in range(4)):
        raise ValueError("fixed_batch_limits_required")
    ids=[t["task_id"] for t in tasks]
    hidden={r["task_id"]:r for r in hidden_rows}
    if len(set(ids))!=12 or len(hidden_rows)!=12 or set(hidden)!=set(ids):
        raise ValueError("bundle_task_mismatch")
    for task in tasks:
        if set(task["arm_order"])!={"filler","empty"} or len(task["decisions"])!=2:
            raise ValueError("invalid_arm_order")
        if [d["arm"] for d in task["decisions"]]!=task["arm_order"] or any(d["task_id"]!=task["task_id"] for d in task["decisions"]):
            raise ValueError("decision_task_mismatch")
        for choice in task["decisions"]:
            if type(choice["generation_complete"]) is not bool or (choice["code"] is not None and
                    (not isinstance(choice["code"],str) or not choice["generation_complete"])):
                raise ValueError("invalid_selected_decision")
        row=hidden[task["task_id"]]
        if set(row)!={"task_id","code_prompt","canonical_solution","test_code"} or any(not isinstance(row[k],str) for k in row):
            raise ValueError("unexpected_bundle_fields")
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    # A crash or completed attempt both prohibit silent rerun of this batch.
    durable(output/"started.json",{"batch_index":batch["batch_index"],"task_ids":ids,"max_attempts":1})
    started=clock();count=0;results=[]
    def execute(tid,arm,code,test,entry):
        nonlocal count
        if not base.program_fits(clock()-started,2400,count,36):
            return {"raw_status":"not_run","reason":"full_program_budget_unavailable"}
        count+=1
        key={"task_id":tid,"arm":arm,"program_index":count,"code_sha256":hashlib.sha256(code.encode()).hexdigest(),"test_code_sha256":hashlib.sha256(test.encode()).hexdigest()}
        durable(output/"active-program.json",key)
        tick=clock()
        try:
            result=evaluate(code,test,entry)
        except Exception as exc:
            result={"raw_status":"wrapper_exception","error_type":type(exc).__name__}
        result=dict(result,**key,driver_program_seconds=clock()-tick)
        durable(output/("program-%03d.json"%count),result)
        (output/"active-program.json").unlink()
        return result
    for task in tasks:
        tid=task["task_id"];h=hidden[tid]
        if task.get("preserve_invalid_reference") is not (tid == "BigCodeBench/657"):
            raise ValueError("cached_reference_policy_changed")
        reference = ({"raw_status":"cached_invalid_reference","reason":"preserved_parent_invalid_reference_no_retry"}
                     if task["preserve_invalid_reference"] else
                     execute(tid,"reference",h["code_prompt"]+h["canonical_solution"],h["test_code"],task["entry_point"]))
        result={"task_id":tid,"programs":{"reference":reference},"outcomes":{},"reasons":{}}
        for choice in task["decisions"]:
            arm=choice["arm"];candidate=None
            if base.valid_pass(reference) and choice["code"] is not None:
                candidate=execute(tid,arm,choice["code"],h["test_code"],task["entry_point"])
                result["programs"][arm]=candidate
            outcome=base.candidate_outcome(reference,candidate,choice["generation_complete"],choice["code"] is not None)
            result["outcomes"][arm]=outcome["outcome"];result["reasons"][arm]=outcome["reason"]
        with (output/"task-results.jsonl").open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(result)+"\n");stream.flush();os.fsync(stream.fileno())
        results.append(result)
    summary={"batch_index":batch["batch_index"],"task_count":12,"program_runs":count,"driver_seconds":clock()-started,"max_attempts":1}
    durable(output/"summary.json",summary)
    return results,summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["validate", "run"])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--batch", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.mode == "validate":
        if os.environ.get("GITHUB_ACTIONS") == "true":
            if (os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
                    or os.environ.get("GITHUB_RUN_NUMBER") != "1"):
                raise ValueError("no_scoring_retries_or_second_dispatch")
            intent = json.loads((args.root / "runs" / RUN / "scoring-dispatch-intent.json").read_text())
            if (intent["workflow"] != WORKFLOW or intent["max_dispatches"] != 1
                    or intent["batches"] != [0, 1, 2, 3]):
                raise ValueError("invalid_dispatch_intent")
        validate(args.root)
        print("Source, selection seal and four two-control payloads verified")
        return
    from bigcode_synthetic_preflight import require_container
    isolation = require_container()  # Refuse host execution before reading payloads.

    batch, hidden = load_batch(args.inputs, args.batch)
    args.output.mkdir(parents=True, exist_ok=True)
    durable(args.output / "runtime.json", {"batch_index": args.batch, "isolation": isolation,
            "max_attempts": 1, "driver_seconds": 2400, "max_program_runs": 36})
    for name in ("pip-freeze.txt", "pin-audit.json"):
        (args.output / name).write_bytes((Path("/app") / name).read_bytes())
    signal.alarm(2400)
    _, summary = score_batch(batch, hidden, args.output / "scores")
    signal.alarm(0)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
