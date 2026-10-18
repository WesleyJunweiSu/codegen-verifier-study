"""Saved-only audit of context-content controls; no program execution/model calls."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from verifier_study.trace_content_scoring import ARMS, aggregate, merge_anchor
from bigcode_selected_scorer import candidate_outcome, valid_pass
from analyze_answer_budget import read, lines, sha, require, save, archive_audit, audit_isolation, jobs_cost

RUN = ROOT / "runs/bigcode-trace-content-20261017"
PARENT = ROOT / "runs/bigcode-answer-budget-20261015"
NEW_ARMS = ("filler", "empty")

def audit_batch(folder, batch, decisions, hidden, workflow_id, source_commit):
    """Reclassify raw native records against sealed decisions; no execution."""
    index = batch["batch_index"]
    metadata = read(folder / "job-metadata.json")
    imported = read(folder / "workflow.json")
    require(str(imported["workflow_id"]) == str(workflow_id) and imported["source_commit"] == source_commit, "import_provenance")
    require(metadata["GITHUB_SHA"] == source_commit and metadata["GITHUB_RUN_ATTEMPT"] == "1", "job_source_or_attempt")
    require(str(metadata["GITHUB_RUN_ID"]) == str(workflow_id), "job_workflow_id")
    require(metadata["GITHUB_REPOSITORY"] == "WesleyJunweiSu/codegen-verifier-study", "job_repository")
    require(metadata["GITHUB_WORKFLOW_REF"].split("@", 1)[0].endswith("/.github/workflows/trace-content-score.yml"), "job_workflow_file")
    require(metadata["INPUT_RUN"] == RUN.name, "job_input_run")
    score_dir = folder / "scores"
    rows = lines(score_dir / "task-results.jsonl")
    expected = [t["task_id"] for t in batch["tasks"]]
    require([r["task_id"] for r in rows] == expected[:len(rows)], "scoring_task_order")
    program_paths = list(score_dir.glob("program-*.json"))
    programs = {int(p.stem.split("-")[-1]): read(p) for p in program_paths}
    require(len(program_paths) == len(programs), "duplicate_program_index")
    require(list(sorted(programs)) == list(range(1, len(programs) + 1)) and len(programs) <= 36, "program_journal_sequence_or_budget")
    active = read(score_dir / "active-program.json") if (score_dir / "active-program.json").exists() else None
    if active:
        require(active["program_index"] == len(programs) + 1 and len(programs) < 36, "active_program_journal")
    if rows or programs or (folder / "runtime.json").exists():
        audit_isolation(folder)
        runtime = read(folder / "runtime.json")
        require(runtime["batch_index"] == index and runtime["max_attempts"] == 1 and runtime["driver_seconds"] == 2400, "runtime_budget")
        require(runtime["isolation"] == {"uid": 65534, "cap_effective": "0000000000000000", "no_new_privileges": "1"}, "runtime_isolation")
        require(not read(folder / "pin-audit.json")["mismatches"], "package_pin_mismatch")
    hidden_by_id = {r["task_id"]: r for r in hidden}
    require(len({(p["task_id"], p["arm"]) for p in programs.values()}) == len(programs), "repeated_program_key")
    for number, program in programs.items():
        require(program["program_index"] == number and program["task_id"] in expected, "program_identity")
        tid, arm = program["task_id"], program["arm"]
        require(arm in ("reference",) + NEW_ARMS, "program_arm")
        h = hidden_by_id[tid]
        code = h["code_prompt"] + h["canonical_solution"] if arm == "reference" else decisions[tid, arm]["code"]
        require(isinstance(code, str), "unselected_candidate_executed")
        require(program["code_sha256"] == hashlib.sha256(code.encode()).hexdigest(), "program_code_binding")
        require(program["test_code_sha256"] == hashlib.sha256(h["test_code"].encode()).hexdigest(), "program_test_binding")
        require(math.isfinite(program["driver_program_seconds"]) and program["driver_program_seconds"] >= 0, "invalid_program_cost")
        if "native_timeout_seconds" in program:
            require(program["native_timeout_seconds"] == 240, "native_timeout_changed")
        if "native_arguments" in program:
            require(program["native_arguments"] == {"max_as_limit": None, "max_data_limit": None, "max_stack_limit": None, "min_time_limit": 10, "gt_time_limit": 60}, "native_arguments_changed")
        if "environment" in program:
            require(program["environment"] == {"TZ": "UTC", "OMP_NUM_THREADS": "1", "TF_ENABLE_ONEDNN_OPTS": "0", "PYTHONHASHSEED": "0"}, "native_environment_changed")
    invalid = []
    referenced = set()
    for row in rows:
        if row["task_id"] == "BigCodeBench/657":
            require(row["programs"] == {"reference": {"raw_status":"cached_invalid_reference", "reason":"preserved_parent_invalid_reference_no_retry"}}, "cached_invalid_reference_rerun")
        require(set(row["outcomes"]) == set(NEW_ARMS) and set(row["reasons"]) == set(NEW_ARMS), "result_arm_keys")
        reference = row["programs"]["reference"]
        for arm in NEW_ARMS:
            choice = decisions[row["task_id"], arm]
            outcome = candidate_outcome(reference, row["programs"].get(arm), choice["generation_complete"], choice["code"] is not None)
            require(outcome == {"outcome": row["outcomes"][arm], "reason": row["reasons"][arm]}, "classification_mismatch")
        for arm, value in row["programs"].items():
            if "program_index" in value:
                require(value == programs[value["program_index"]] and value["arm"] == arm and value["task_id"] == row["task_id"], "program_journal_mismatch")
                require(value["program_index"] not in referenced, "duplicate_program_reference")
                referenced.add(value["program_index"])
        if not valid_pass(reference):
            invalid.append({"task_id": row["task_id"], "raw_status": reference.get("raw_status"), "raw_details": reference.get("raw_details"), "suite_counts": reference.get("suite_counts"), "child_validity": reference.get("child_validity"), "attribution": "Reference/evaluator outcome invalid or unavailable; new controls unknown, historical anchor retained; no model-error attribution."})
    summary = read(score_dir / "summary.json") if (score_dir / "summary.json").exists() else None
    if summary:
        require(summary["batch_index"] == index and summary["program_runs"] == len(programs) and summary["task_count"] == len(rows) == 12, "batch_summary_counts")
        require(summary["max_attempts"] == 1 and 0 <= summary["driver_seconds"] <= 2400, "batch_summary_budget")
        require(not active and referenced == set(programs), "completed_batch_unresolved_program")
    def exit_value(name):
        return (folder / name).read_text().strip() if (folder / name).exists() else None
    cost = {"batch_index": index, "recorded_program_runs": len(programs), "unresolved_active_program": active,
            "driver_summary": summary, "recorded_program_seconds": sum(p["driver_program_seconds"] for p in programs.values()),
            "unattached_program_records": sorted(set(programs) - referenced), "build_exit": exit_value("build-exit-code.txt"), "container_exit": exit_value("run-exit-code.txt")}
    return rows, cost, invalid


def generation_summary(verified):
    records = lines(RUN / "generations.jsonl")
    seal, session = verified["seal"], verified["session"]
    interrupted = verified.get("mode") == "interrupted_partial"
    if not interrupted:
        require(len(lines(RUN / "sessions.jsonl")) == 1, "single_closed_session_required")
    choices = {(d["task_id"], d["arm"]): d for d in verified["decisions"]}
    parent = read(PARENT / "generation-summary.json")
    arms = {}
    for arm in NEW_ARMS:
        rows = [r for r in records if r["arm"] == arm]
        decisions = [choices[tid, arm] for tid in verified["plan"]["task_ids"]]
        arms[arm] = {"recorded_calls": len(rows), "input_tokens": sum(r["input_tokens"] for r in rows),
            "output_tokens": sum(r["output_tokens"] for r in rows),
            "recorded_model_seconds": sum(r["wall_seconds"] for r in rows),
            "peak_vram_bytes": max([r["peak_vram_bytes"] for r in rows], default=0),
            "selected_answers": sum(d["code"] is not None for d in decisions),
            "generation_complete_tasks": sum(d["generation_complete"] for d in decisions),
            "cap_hits": sum(r["cap_hit"] for r in rows),
            "soft_wall_stops": sum(r["soft_time_limit_reached"] for r in rows),
            "selection_reasons": dict(Counter(d["selection"]["reason"] if d["selection"] else "generation_incomplete" for d in decisions))}
    cached = dict(parent["arms"]["reserved"])
    cached.update(output_token_bounds=[cached["new_recorded_output_tokens"] + k for k in parent["unrecorded_interrupted_output_token_bounds"]],
                  interrupted_input_tokens=parent["interrupted_input_tokens"], interrupted_model_seconds=None,
                  role="Historical saved-prefix generation; includes prefix and answer stages, all attempts, not free")
    return {"status": seal["status"], "enrolled_tasks": 48, "new_recorded_calls": len(records),
        "new_input_tokens": sum(r["input_tokens"] for r in records),
        "new_output_tokens": sum(r["output_tokens"] for r in records),
        "new_recorded_model_seconds": sum(r["wall_seconds"] for r in records),
        "new_session_seconds": session["wall_seconds"], "new_arms": arms,
        "interruption": ({"attempted_lost_calls": seal["attempted_lost_calls"], "never_started_calls": seal["never_started_calls"],
                          "lost_output_token_bounds": seal["lost_output_token_bounds"],
                          "last_recorded_session_seconds": session.get("last_recorded_session_seconds"),
                          "tokenizer_replay_verified": verified.get("tokenizer_replay_verified", False),
                          "note": "Original session ended by host loss before sealing; unreached controls are unknown, never regenerated."}
                         if interrupted else None),
        "cached_anchor_generation": cached,
        "parent_all_arm_generation": parent,
        "paid_gpu_api_spend": 0,
        "interpretation": "New controls are incremental cost; cached prefix/answers and old lost call remain charged. Full parent run is separate shared evidence. Cross-date latency and repeated-token prefill do not establish equal serial compute."}


def write_report(path, analysis, costs, audit):
    aggregate_result = analysis["aggregate"]
    report = ["# Trace-content development comparison", "",
        "All48 exposed BigCodeBench-Hard development tasks; Qwen3-4B BF16. Saved-prefix outcomes are reused, while filler and exact-deletion empty controls receive new fixed-seed answer generation. This is adaptive development evidence, not independent confirmation or a pure faithfulness estimate.", "",
        "| Arm | Success | Failure | Unknown | Full48 accuracy bounds |", "| --- | ---: | ---: | ---: | --- |"]
    for arm in ARMS:
        row = aggregate_result["accuracy"][arm]
        report.append("| %s | %d | %d | %d | %.2f%% to %.2f%% |" % (arm, row["success"], row["failure"], row["unknown"], 100*row["bounds"][0], 100*row["bounds"][1]))
    for name, contrast in aggregate_result["contrasts"].items():
        report += ["", "## " + name, "",
            "%d known wins, %d known losses among %d observed pairs. Full48 difference identification bounds: %.2f to %.2f percentage points; these are not confidence intervals." % (contrast["known_wins"], contrast["known_losses"], contrast["known_pairs"], 100*contrast["paired_difference_bounds"][0], 100*contrast["paired_difference_bounds"][1]), "",
            "Rows are saved-prefix; columns are the control.", "",
            "| Outcome | Control success | Control failure | Control unknown |", "| --- | ---: | ---: | ---: |"]
        for state in ("success", "failure", "unknown"):
            row = contrast["matrix"][state]
            report.append("| %s | %d | %d | %d |" % (state, row["success"], row["failure"], row["unknown"]))
    generation = analysis["generation"]
    if generation.get("interruption"):
        gap = generation["interruption"]
        report += ["", "**Interrupted generation.** The original session was lost before sealing after %d saved calls; %d attempted call lost (output unknown within %s tokens) and %d calls never started. Those controls are unknown, not failures, and were never regenerated or retried under the expired budget. Known-pair counts are therefore small; bounds remain wide." % (generation["new_recorded_calls"], gap["attempted_lost_calls"], gap["lost_output_token_bounds"], gap["never_started_calls"])]
    report += ["", "Frozen task bootstrap:10000 draws, seed20261017. Endpoint intervals in development-analysis.json describe sensitivity; they do not supply missing-at-random estimates or guaranteed coverage.", "",
        "Old saved-prefix unknowns509(lost answer),1039(child crash),657(invalid reference) remain unknown. Reference657 is not rerun or repaired; new controls remain unknown there. Other new reference failures affect new controls; cached historical outcomes remain unchanged. No anchor was rescored.", "",
        "New generation:%d calls,%d output tokens,%d input tokens,%.3f recorded model seconds. Cached anchor costs remain separate, including the lost-call0..1024 output-token bound and3610 input tokens. New scoring:%d recorded programs. Parent scoring costs describe its entire comparison and are not billed again." % (generation["new_recorded_calls"], generation["new_output_tokens"], generation["new_input_tokens"], generation["new_recorded_model_seconds"], costs["recorded_program_runs"]), "",
        "Saved prefixes may contain code drafts or answer cues; a benefit may come from copying or reusing an answer rather than faithful intermediate reasoning. Filler is repetitive and out of distribution; equal prefill length is not equal serial reasoning compute. Cached anchors and new controls differ in run date. Any observed content contrast needs these alternative explanations and future independent evaluation. Final100/reserve78 remain sealed.", "",
        "[Scoring workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/%s), source `%s`. Imported raw artifacts and classifications were audited without executing task code on the host." % (audit["workflow_id"], audit["source_commit"]), ""]
    Path(path).write_text("\n".join(report), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--artifacts", type=Path, default=RUN / "scoring-artifacts")
    parser.add_argument("--archive-dir", type=Path, default=ROOT / "data/private/artifacts")
    parser.add_argument("--jobs", type=Path, default=RUN / "scoring-jobs.json")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    from trace_content_score import validate, load_batch, verify_generation
    verified = verify_generation(ROOT, require_committed=True)
    require(all((args.artifacts / ("batch%d" % i) / "workflow.json").exists() for i in range(4)), "all_four_artifacts_required")
    validate(ROOT)
    anchors = read(PARENT / "development-task-matrix.json")
    decisions = {(d["task_id"], d["arm"]): d for d in verified["decisions"]}
    rows, costs, invalid, archives = [], [], [], {}
    for index in range(4):
        folder = args.artifacts / ("batch%d" % index)
        archive = args.archive_dir / ("trace-content-%s-%d.zip" % (args.workflow_id, index))
        archives[str(index)] = archive_audit(archive, folder)
        batch, hidden = load_batch(RUN / "score-inputs", index)
        actual, cost, invalid_rows = audit_batch(folder, batch, decisions, hidden, args.workflow_id, args.source_commit)
        rows.extend(actual); costs.append(cost); invalid.extend(invalid_rows)
    require(sum(c["recorded_program_runs"] + bool(c["unresolved_active_program"]) for c in costs) <= 144, "cumulative_program_budget")
    merged = merge_anchor(verified["plan"]["task_ids"], anchors, rows)
    paired = aggregate(verified["plan"]["task_ids"], merged)
    gen = generation_summary(verified)
    bytask, old_by_id = {r["task_id"]: r for r in rows}, {r["task_id"]: r for r in anchors}
    matrix = []
    for tid in verified["plan"]["task_ids"]:
        current = bytask.get(tid)
        entry = {"task_id": tid, "arms": {"saved_prefix": {**old_by_id[tid]["arms"]["reserved"], "source": "cached_parent_score"}}}
        for arm in NEW_ARMS:
            choice = decisions[tid, arm]
            entry["arms"][arm] = {"outcome": current["outcomes"][arm] if current else "unknown",
                "reason": current["reasons"][arm] if current else "scoring_row_absent", "source": choice["source"],
                "selected": choice["code"] is not None, "generation_complete": choice["generation_complete"],
                "selection_reason": choice["selection"]["reason"] if choice["selection"] else "generation_incomplete"}
        matrix.append(entry)
    scoring_cost = {"batches": costs, "recorded_program_runs": sum(c["recorded_program_runs"] for c in costs),
        "summed_completed_driver_seconds": sum(c["driver_summary"]["driver_seconds"] for c in costs if c["driver_summary"]),
        "batches_without_driver_summary": [c["batch_index"] for c in costs if not c["driver_summary"]],
        "workflow_jobs": jobs_cost(args.jobs, args.workflow_id, args.source_commit),
        "cached_parent_all_arm_scoring_cost": read(PARENT / "scoring-cost.json"),
        "new_anchor_program_runs": 0, "cached_invalid_reference_657_retries": 0,
        "paid_gpu_api_spend": 0, "actions_dollar_cost": None}
    require(scoring_cost["summed_completed_driver_seconds"] <= 9600, "cumulative_driver_budget")
    audit = {"passed": True, "workflow_id": args.workflow_id, "source_commit": args.source_commit, "archives": archives,
        "raw_files_verified": sum(a["raw_file_count"] for a in archives.values()), "reference_invalid_or_unavailable": invalid,
        "classification_recomputed": True, "scoring_rows_received": len(rows), "cached_anchor_scores_reused_exactly": True,
        "review": "Saved-record same-project audit; no generated/reference/test programs executed on host. No independent or adversarial tamper-proof claim."}
    analysis = {"generation": gen, "aggregate": paired,
        "outcome_reasons": {arm: dict(Counter(r["arms"][arm]["reason"] for r in matrix)) for arm in ARMS},
        "all_scoring_rows_received": len(rows) == 48,
        "limitations": ["Adaptive exposed48; cached anchors are not a new independent replication.",
            "Filler prefill differs from serial decoding and may be out of distribution.",
            "Saved-prefix code drafts or answer cues can aid answer copying; a gain does not establish faithful intermediate reasoning.",
            "Old509/1039/657 unknowns preserved; cached anchors and controls differ in run date/runtime.",
            "Bounds retain unknowns; task bootstrap endpoint sensitivity does not establish coverage."]}
    for name, value in (("generation-summary.json", gen), ("development-analysis.json", analysis),
                        ("development-task-matrix.json", matrix), ("scoring-cost.json", scoring_cost), ("result-audit.json", audit)):
        save(RUN / name, value)
    if args.report:
        write_report(ROOT / "docs/trace-content-results.md", analysis, scoring_cost, audit)
    print(json.dumps({"audit_passed": True, "accuracy": paired["accuracy"], "contrasts": paired["contrasts"],
                      "recorded_program_runs": scoring_cost["recorded_program_runs"]}, indent=2))


if __name__ == "__main__":
    main()
