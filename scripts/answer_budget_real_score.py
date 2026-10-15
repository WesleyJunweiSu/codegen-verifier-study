"""Validate sealed three-arm transport; run programs only in restricted Docker."""
import argparse
import json
import os
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src").exists():
    sys.path.insert(0, str(ROOT / "src"))
from bigcode_transport import digest, unpack
from verifier_study.answer_budget_scoring import batches
from verifier_study.bigcode_scoring import sha

RUN = "bigcode-answer-budget-20261015"
WORKFLOW = "answer-budget-score.yml"
REQUIRED_SOURCES = {
    "scripts/answer_budget_recovery.py", "scripts/answer_budget_real_score.py",
    "scripts/answer_budget_score_batch.py", "scripts/prepare_answer_budget_scores.py",
    "src/verifier_study/answer_budget_scoring.py", "src/verifier_study/answer_budget.py",
    "src/verifier_study/bigcode_budget.py", "src/verifier_study/bigcode_scoring.py",
    "scripts/bigcode_real_score.py", "scripts/bigcode_score_batch.py",
    "scripts/bigcode_transport.py", "scripts/bigcode_scoring_runtime.py",
    "scripts/bigcode_selected_scorer.py", "scripts/bigcode_synthetic_preflight.py",
    "tests/test_answer_budget_scoring.py", "docker/answer-budget/Dockerfile",
    ".github/workflows/answer-budget-score.yml", "configs/answer-budget-development.json",
    "configs/bigcode-scoring-release.json",
}


def verify_generation(root):
    # The recovery audit is JSON/hash-only and refuses unsealed or live work.
    # It verifies the frozen selection replay audit and all interruption costs.
    from answer_budget_recovery import audit_seal
    if Path(root).resolve() != ROOT.resolve():
        raise ValueError("unexpected_repository_root")
    return audit_seal(require_committed=False)


def verify_release(root):
    root = Path(root)
    release = json.loads((root / "configs/answer-budget-scoring-release.json").read_text())
    if release["status"] != "answer_budget_scoring_ready":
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
    required = {"runs/bigcode-budget-development-20261010/score-inputs/" + name
                for name in ("manifest.json", "enrollment.json", "batch-0.json",
                             "batch-1.json", "batch-2.json", "batch-3.json")}
    if set(release["parent_cache_sha256"]) != required:
        raise ValueError("parent_cache_binding_keys")
    for name, expected in release["parent_cache_sha256"].items():
        if sha(root / name) != expected:
            raise ValueError("parent_cache_changed:" + name)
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
    if (batch["driver_seconds"] != 3300 or batch["max_program_runs"] != 48
            or batch["max_attempts"] != 1):
        raise ValueError("fixed_batch_limits_required")
    return batch, hidden


def validate(root):
    root = Path(root).resolve()
    verified = verify_generation(root)  # No hidden cache/payload access before seal.
    release = verify_release(root)
    folder = root / "runs" / RUN / "score-inputs"
    enrollment = json.loads((folder / "enrollment.json").read_text())
    expected = {"scope": "visible_selected_answers_only",
                "generation_bindings": verified["bindings"], "batches": batches(verified)}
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
    return manifest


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
        print("Source, recovered selection seal and four three-arm payloads verified")
        return
    from bigcode_synthetic_preflight import require_container
    isolation = require_container()  # Refuse host execution before reading payloads.
    from answer_budget_score_batch import durable, score_batch
    batch, hidden = load_batch(args.inputs, args.batch)
    args.output.mkdir(parents=True, exist_ok=True)
    durable(args.output / "runtime.json", {"batch_index": args.batch, "isolation": isolation,
            "max_attempts": 1, "driver_seconds": 3300, "max_program_runs": 48})
    for name in ("pip-freeze.txt", "pin-audit.json"):
        (args.output / name).write_bytes((Path("/app") / name).read_bytes())
    signal.alarm(3300)
    _, summary = score_batch(batch, hidden, args.output / "scores")
    signal.alarm(0)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
