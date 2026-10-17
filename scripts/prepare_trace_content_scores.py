"""Export three-arm payloads from the immutable parent development cache.

Requires committed generation, replay audit and scorer release first. No raw
dataset projection, generated code execution or final-data access.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from trace_content_score import RUN, verify_generation, verify_release
from bigcode_transport import digest, pack
from verifier_study.trace_content_scoring import batches
from verifier_study.bigcode_scoring import sha


def committed(name, expected):
    value = subprocess.check_output(["git", "-c", "safe.directory=" + ROOT.as_posix(),
                                     "show", "HEAD:" + name], cwd=ROOT)
    if hashlib.sha256(value).hexdigest() != expected:
        raise ValueError("uncommitted_freeze:" + name)


def main():
    verified = verify_generation(ROOT)  # Seal/audit first; no hidden read.
    release = verify_release(ROOT)     # Hashes only; no hidden content loaded.
    release_name = "configs/trace-content-scoring-release.json"
    committed(release_name, sha(ROOT / release_name))
    for name, expected in {**verified["bindings"], **release["source_sha256"],
                           **release["parent_cache_sha256"], **release["anchor_bindings_sha256"]}.items():
        committed(name, expected)
    run = ROOT / "runs" / RUN
    target = run / "score-inputs"
    if target.exists():
        raise ValueError("payload_directory_exists_no_automatic_retry")
    with (run / "cached-hidden-export-started.json").open("x", encoding="utf-8") as stream:
        json.dump({"task_ids": verified["plan"]["task_ids"], "source": "sealed parent development payloads",
                   "raw_dataset_access": False, "final_rows_returned": 0, "automatic_retries": 0}, stream)
    # The old immutable validator also verifies native/source/generation bindings.
    from answer_budget_real_score import validate as validate_parent, load_batch as load_parent
    parent_manifest = validate_parent(ROOT)
    if parent_manifest["source_sha256"] != release["dataset_source_sha256"]:
        raise ValueError("parent_dataset_identity_changed")
    parent = ROOT / "runs/bigcode-answer-budget-20261015/score-inputs"
    hidden = []
    for index in range(4):
        _, rows = load_parent(parent, index)
        hidden.extend(rows)
    if [r["task_id"] for r in hidden] != verified["plan"]["task_ids"]:
        raise ValueError("parent_development_order_changed")
    enrollment = {"scope": "visible_selected_answers_only", "generation_bindings": verified["bindings"],
                  "anchor_bindings": release["anchor_bindings_sha256"], "batches": batches(verified)}
    # Public scaffold equality is already checked by the parent's committed export.
    public = {r["task_id"]: {"code_prompt": r["code_prompt"],
              "entry_point": verified["inputs"][(r["task_id"], "filler")]["entry_point"]} for r in hidden}
    target.mkdir()
    manifest = {"enrollment_sha256": digest(enrollment), "payload_sha256": {},
                "logical_task_count": 48, "final_rows_returned": 0,
                "source_sha256": release["dataset_source_sha256"],
                "parent_cache_sha256": release["parent_cache_sha256"],
                "read_boundary": "Only previously projected, hash-bound 48-development cache; no raw dataset access"}
    (target / "enrollment.json").write_text(json.dumps(enrollment, indent=2) + "\n", encoding="utf-8", newline="\n")
    for index in range(4):
        payload = pack(enrollment, index, hidden[index * 12:(index + 1) * 12], public)
        path = target / ("batch-%d.json" % index)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
        manifest["payload_sha256"][str(index)] = {"canonical": digest(payload), "file": sha(path)}
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Exported four three-arm development payloads from existing cache; no raw projection or execution")


if __name__ == "__main__":
    main()
