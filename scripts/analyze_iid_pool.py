"""Saved-only audit and frozen analysis of the complete-pool iid scoring; no program execution or model calls.

After the one `iid-pool-score.yml` dispatch, download its eight artifacts to
data/private/artifacts/iid-pool-<workflow_id>-<i>.zip, import each with
scripts/import_artifact.py into runs/<run>/scoring-artifacts/batch<i>, then:

    python -B scripts/analyze_iid_pool.py --workflow-id <id> --source-commit <sha> --report

Every program record is rebound to the sealed pool and hidden test hashes, the
execution order is checked against the frozen schedule, and every candidate
state and selector outcome is recomputed from raw records. The analysis itself
is `iid_pool_scoring.aggregate` (frozen before generation); this script adds
cost accounting, the per-task matrix and the Markdown report only.
"""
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
sys.path.insert(0, str(ROOT / "scripts"))
from verifier_study.iid_pool_scoring import (ARMS, BATCHES, DRIVER_SECONDS, INVALID_REFERENCE, MAX_PROGRAM_RUNS,  # noqa: E402
                                             ORACLE, SELECTORS, TASKS_PER_BATCH, aggregate, merge_anchor, schedule,
                                             task_outcomes)
from bigcode_selected_scorer import candidate_outcome, valid_pass  # noqa: E402
from analyze_answer_budget import read, lines, require, save, archive_audit, audit_isolation  # noqa: E402
import iid_pool_score as scorer  # noqa: E402

PARENT = ROOT / "runs/bigcode-answer-budget-20261015"
WORKFLOW_FILE = "/.github/workflows/iid-pool-score.yml"
CACHED_INVALID = {"raw_status": "cached_invalid_reference", "reason": "preserved_parent_invalid_reference_no_retry"}
NOT_RUN = {"raw_status": "not_run", "reason": "full_program_budget_unavailable"}
TOTAL_PROGRAMS, TOTAL_DRIVER_SECONDS = BATCHES * MAX_PROGRAM_RUNS, BATCHES * DRIVER_SECONDS
NATIVE_ARGUMENTS = {"max_as_limit": None, "max_data_limit": None, "max_stack_limit": None, "min_time_limit": 10, "gt_time_limit": 60}
NATIVE_ENVIRONMENT = {"TZ": "UTC", "OMP_NUM_THREADS": "1", "TF_ENABLE_ONEDNN_OPTS": "0", "PYTHONHASHSEED": "0"}


def sha_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def audit_batch(folder, batch, hidden, run_id, workflow_id, source_commit):
    """Recompute one batch from its raw program records; returns (rows, cost, invalid references)."""
    folder, index = Path(folder), batch["batch_index"]
    imported, metadata = read(folder / "workflow.json"), read(folder / "job-metadata.json")
    require(str(imported["workflow_id"]) == str(workflow_id) and imported["source_commit"] == source_commit, "import_provenance")
    require(metadata["GITHUB_SHA"] == source_commit and metadata["GITHUB_RUN_ATTEMPT"] == "1", "job_source_or_attempt")
    require(str(metadata["GITHUB_RUN_ID"]) == str(workflow_id), "job_workflow_id")
    require(metadata["GITHUB_REPOSITORY"] == "WesleyJunweiSu/codegen-verifier-study", "job_repository")
    require(metadata["GITHUB_WORKFLOW_REF"].split("@", 1)[0].endswith(WORKFLOW_FILE), "job_workflow_file")
    require(metadata["INPUT_RUN"] == run_id, "job_input_run")
    tasks = {t["task_id"]: t for t in batch["tasks"]}
    hidden = {h["task_id"]: h for h in hidden}
    require(list(tasks) == list(hidden), "hidden_order")
    score_dir = folder / "scores"
    rows = lines(score_dir / "task-results.jsonl")
    require([r["task_id"] for r in rows] == list(tasks)[:len(rows)], "scoring_task_order")
    paths = list(score_dir.glob("program-*.json"))
    programs = {int(p.stem.split("-")[-1]): read(p) for p in paths}
    require(len(paths) == len(programs), "duplicate_program_index")
    require(sorted(programs) == list(range(1, len(programs) + 1)) and len(programs) <= MAX_PROGRAM_RUNS,
            "program_journal_sequence_or_budget")
    active = read(score_dir / "active-program.json") if (score_dir / "active-program.json").exists() else None
    if active:
        require(active["program_index"] == len(programs) + 1 and len(programs) < MAX_PROGRAM_RUNS, "active_program_journal")
    if rows or programs or (folder / "runtime.json").exists():
        audit_isolation(folder)
        runtime = read(folder / "runtime.json")
        require(runtime["batch_index"] == index and runtime["max_attempts"] == 1 and runtime["driver_seconds"] == DRIVER_SECONDS
                and runtime["max_program_runs"] == MAX_PROGRAM_RUNS, "runtime_budget")
        require(runtime["isolation"] == {"uid": 65534, "cap_effective": "0000000000000000", "no_new_privileges": "1"}, "runtime_isolation")
        require(not read(folder / "pin-audit.json")["mismatches"], "package_pin_mismatch")
    # Bind every executed program to the sealed pool or the reference, and to the hidden test.
    keyed = {}
    for number in sorted(programs):
        program = programs[number]
        tid, key = program["task_id"], program["program"]
        require(program["program_index"] == number and tid in tasks, "program_identity")
        require((tid, key) not in keyed, "repeated_program_key")
        h = hidden[tid]
        if key == "reference":
            require(tid != INVALID_REFERENCE, "cached_invalid_reference_rerun")
            code = h["code_prompt"] + h["canonical_solution"]
        else:
            require(key in {c["code_sha256"] for c in tasks[tid]["candidates"]}, "program_not_in_sealed_pool")
            code = next(c["code"] for c in tasks[tid]["candidates"] if c["code_sha256"] == key)
        require(program["code_sha256"] == sha_text(code) and (key == "reference" or key == program["code_sha256"]), "program_code_binding")
        require(program["test_code_sha256"] == sha_text(h["test_code"]), "program_test_binding")
        require(math.isfinite(program["driver_program_seconds"]) and program["driver_program_seconds"] >= 0, "invalid_program_cost")
        if "native_timeout_seconds" in program:
            require(program["native_timeout_seconds"] == 240, "native_timeout_changed")
        if "native_arguments" in program:
            require(program["native_arguments"] == NATIVE_ARGUMENTS, "native_arguments_changed")
        if "environment" in program:
            require(program["environment"] == NATIVE_ENVIRONMENT, "native_environment_changed")
        keyed[tid, key] = program
    # Execution order must be the frozen schedule (references and selected candidates first), with skips only.
    order = [(programs[n]["task_id"], programs[n]["program"]) for n in sorted(programs)]
    planned = iter(schedule(batch))
    require(all(any(step == item for step in planned) for item in order), "execution_order_not_frozen_schedule")
    invalid = []
    for row in rows:
        tid, task = row["task_id"], tasks[row["task_id"]]
        reference = row["reference"]
        if tid == INVALID_REFERENCE:
            require(reference == CACHED_INVALID, "cached_invalid_reference_rerun")
        elif "program_index" in reference:
            require(reference == keyed.get((tid, "reference")), "reference_journal_mismatch")
        else:
            require(reference == NOT_RUN and (tid, "reference") not in keyed, "reference_journal_mismatch")
        ok = valid_pass(reference)
        if not ok:
            require(not any(t == tid and k != "reference" for t, k in keyed), "candidate_run_after_invalid_reference")
        states = {c["code_sha256"]: candidate_outcome(reference, keyed.get((tid, c["code_sha256"])), True, True)["outcome"]
                  for c in task["candidates"]}
        require(row["candidate_states"] == states, "candidate_state_mismatch")
        require(row["outcomes"] == task_outcomes(task, ok, states), "classification_mismatch")
        require(row["programs_run"] == sum(1 for t, _ in keyed if t == tid), "programs_run_count")
        if not ok:
            invalid.append({"task_id": tid, "raw_status": reference.get("raw_status"), "raw_details": reference.get("raw_details"),
                            "suite_counts": reference.get("suite_counts"),
                            "attribution": "Reference/evaluator outcome invalid or unavailable; pool outcomes unknown, anchors retained."})
    summary = read(score_dir / "summary.json") if (score_dir / "summary.json").exists() else None
    if summary:
        require(summary["batch_index"] == index and summary["program_runs"] == len(programs)
                and summary["task_count"] == len(rows) == TASKS_PER_BATCH, "batch_summary_counts")
        require(summary["max_attempts"] == 1 and 0 <= summary["driver_seconds"] <= DRIVER_SECONDS, "batch_summary_budget")
        require(not active, "completed_batch_unresolved_program")

    def exit_value(name):
        return (folder / name).read_text().strip() if (folder / name).exists() else None
    candidates = sum(len(t["candidates"]) for t in batch["tasks"])
    cost = {"batch_index": index, "recorded_program_runs": len(programs), "unresolved_active_program": active,
            "driver_summary": summary, "recorded_program_seconds": sum(p["driver_program_seconds"] for p in programs.values()),
            "unique_candidates": candidates, "candidate_runs": sum(1 for _, k in keyed if k != "reference"),
            "build_exit": exit_value("build-exit-code.txt"), "container_exit": exit_value("run-exit-code.txt")}
    return rows, cost, invalid


def _arm_cost(rows):
    return {"calls": len(rows), "input_tokens": sum(r["input_tokens"] for r in rows),
            "output_tokens": sum(r["output_tokens"] for r in rows),
            "recorded_model_seconds": sum(r["wall_seconds"] for r in rows),
            "cap_hits": sum(bool(r["cap_hit"]) for r in rows),
            "soft_wall_stops": sum(bool(r["soft_time_limit_reached"]) for r in rows),
            "eligible": sum(bool(r["selection"]["eligible"]) for r in rows),
            "peak_vram_bytes": max([r["peak_vram_bytes"] for r in rows], default=0)}


def generation_summary(verified, out):
    """Costs of the whole pool by source, plus pool shape. Nothing is free: cached and prior rows stay charged."""
    import iid_pool as gen
    plan, seal, session = verified["plan"], verified["seal"], verified["session"]
    cached, prior, new = read(out / "cached-pool.json"), gen.prior_rows(out), lines(out / "generations.jsonl")
    pool = cached + prior + new
    sleep_calls = [r for r in prior if r["wall_seconds"] > gen.CFG["limits"]["soft_call_seconds"] + gen.CFG["limits"]["call_hard_grace_seconds"]]
    by_selector = {name: [d for d in verified["decisions"] if d["selector"] == name] for name in SELECTORS}
    s2 = [d for d in by_selector["s2_ast_cluster"] if d["status"] == "selected"]
    per_task = Counter(r["task_id"] for r in pool)
    anchors = read(PARENT / "generation-summary.json")["arms"]

    def anchor_cost(arm):
        a = anchors[arm]
        return {"calls": a["cached_calls"] + a["new_recorded_calls"], "input_tokens": a["cached_input_tokens"] + a["new_recorded_input_tokens"],
                "output_tokens": a["cached_output_tokens"] + a["new_recorded_output_tokens"],
                "recorded_model_seconds": a["cached_model_seconds"] + a["new_recorded_model_seconds"]}
    pool_cost = _arm_cost(pool)
    return {"status": seal["status"], "enrolled_tasks": len(plan["task_ids"]), "complete_pools": seal["complete_pools"],
            "remaining_calls_exist": seal["remaining_calls_exist"],
            "sources": {"cached_parent_index0": _arm_cost(cached), "prior_interrupted_run": _arm_cost(prior), "new_c1": _arm_cost(new)},
            "pool_total": pool_cost,
            "samples_per_task": {"min": min(per_task.values()), "max": max(per_task.values()),
                                 "median": sorted(per_task.values())[len(per_task) // 2]},
            "prefill_plus_decode_tokens": pool_cost["input_tokens"] + pool_cost["output_tokens"],
            "prior_sleep_truncated_calls": [{"task_id": r["task_id"], "call_index": r["call_index"], "wall_seconds": r["wall_seconds"],
                                             "output_tokens": r["output_tokens"]} for r in sleep_calls],
            "recorded_model_seconds_excluding_sleep": pool_cost["recorded_model_seconds"] - sum(r["wall_seconds"] for r in sleep_calls),
            "new_session_seconds": session["wall_seconds"],
            "selector_status": {name: dict(Counter(d["status"] for d in rows)) for name, rows in by_selector.items()},
            "s2_cluster_size": dict(Counter(d["cluster_size"] for d in s2)),
            "anchor_generation_cost": {arm: anchor_cost(arm) for arm in ("original", "no_trace")},
            "paid_gpu_api_spend": 0,
            "interpretation": "Equal 4096 output-token ceiling per task, not equal realized compute: the pool re-prefills the prompt per call and reasoning decodes one sequence. Model seconds of the prior run include one call stretched by host sleep; see the sleep-excluded total."}


def jobs_cost(path, workflow_id, source_commit):
    if not Path(path).exists():
        return {"available": False, "reason": "No saved GitHub jobs response; do not infer billed cost from driver time."}
    response = read(path)
    jobs = response["jobs"] if isinstance(response, dict) else response
    require(len(jobs) == BATCHES, "unexpected_job_count")

    def seconds(start, end):
        return (datetime.fromisoformat(end.replace("Z", "+00:00")) - datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds() if start and end else None
    result = []
    for job in jobs:
        require(str(job["run_id"]) == str(workflow_id) and job["head_sha"] == source_commit, "jobs_snapshot_source")
        require(job["status"] == "completed", "jobs_not_completed")
        result.append({"job_id": job["id"], "conclusion": job["conclusion"], "span_seconds": seconds(job.get("started_at"), job.get("completed_at"))})
    return {"available": True, "jobs": result, "summed_job_span_seconds": sum(j["span_seconds"] or 0 for j in result),
            "note": "Sum of parallel job spans, not elapsed wall time or billed minutes; dollar cost unmeasured."}


def task_matrix(task_ids, merged, rows, decisions, anchors):
    new_by_id = {r["task_id"]: r for r in rows}
    choices = {(d["task_id"], d["selector"]): d for d in decisions}
    anchor_by_id = {a["task_id"]: a for a in anchors}
    out = []
    for tid, entry in zip(task_ids, merged):
        row = new_by_id.get(tid)
        states = Counter(row["candidate_states"].values()) if row else Counter()
        arms = {arm: dict(anchor_by_id[tid]["arms"][arm], source="cached_parent_score") for arm in ("original", "no_trace")}
        for name in SELECTORS:
            d = choices[tid, name]
            arms[name] = {"outcome": entry["outcomes"][name], "status": d["status"], "selected_call_index": d["selected_call_index"]}
        arms[ORACLE] = {"outcome": entry["outcomes"][ORACLE], "role": "diagnostic"}
        out.append({"task_id": tid, "arms": arms, "scored": row is not None,
                    "pool_samples": choices[tid, SELECTORS[0]]["pool_samples"],
                    "eligible_samples": choices[tid, SELECTORS[0]]["eligible_samples"],
                    "unique_candidate_states": dict(states)})
    return out


def write_report(path, analysis, costs, audit):
    agg, gen = analysis["aggregate"], analysis["generation"]
    pct = lambda x: 100 * x
    report = ["# Budget-matched iid pool on BigCodeBench-Hard development48", "",
              "Qwen3-4B BF16. Each task gets independent nonthinking samples until 4096 output tokens or 32 calls are spent; three visible-only, non-executing selectors pick one answer. Anchors are the cached October15 reasoning (`original`) and single-shot nonthinking (`no_trace`) outcomes. Adaptive exposed development evidence, not independent confirmation.", "",
              "| Arm | Success | Failure | Unknown | Full48 accuracy bounds |", "| --- | ---: | ---: | ---: | --- |"]
    for arm in ARMS:
        row = agg["accuracy"][arm]
        label = arm + (" (diagnostic, not a selected accuracy)" if arm == ORACLE else "")
        report.append("| %s | %d | %d | %d | %.2f%% to %.2f%% |" % (label, row["success"], row["failure"], row["unknown"], pct(row["bounds"][0]), pct(row["bounds"][1])))
    for name, c in agg["contrasts"].items():
        boot = c["bootstrap"]
        report += ["", "## %s (%s)" % (name, c["role"]), "",
                   "%d known wins, %d known losses among %d known pairs. Full48 identification bounds: %.2f to %.2f percentage points; these are not confidence intervals." % (
                       c["known_wins"], c["known_losses"], c["known_pairs"], pct(c["paired_difference_bounds"][0]), pct(c["paired_difference_bounds"][1]))]
        if c["paired_point_estimate"] is not None:
            report.append("All pairs known: paired difference %.2f pp, task-bootstrap 95%% interval %.2f to %.2f pp." % (
                pct(c["paired_point_estimate"]), pct(boot["lower_endpoint_95"][0]), pct(boot["lower_endpoint_95"][1])))
        report += ["", "Rows are %s; columns are %s." % (c["matrix_rows"], c["matrix_columns"]), "",
                   "| Outcome | success | failure | unknown |", "| --- | ---: | ---: | ---: |"]
        for state in ("success", "failure", "unknown"):
            m = c["matrix"][state]
            report.append("| %s | %d | %d | %d |" % (state, m["success"], m["failure"], m["unknown"]))
    total, anchors = gen["pool_total"], gen["anchor_generation_cost"]
    report += ["", "## Cost", "",
               "| Source | Calls | Input tokens | Output tokens | Recorded model seconds |", "| --- | ---: | ---: | ---: | ---: |"]
    for label, row in list(gen["sources"].items()) + [("pool total", total)] + [("anchor " + k, v) for k, v in anchors.items()]:
        report.append("| %s | %d | %d | %d | %.1f |" % (label, row["calls"], row["input_tokens"], row["output_tokens"], row["recorded_model_seconds"]))
    report += ["", "Pool: %d of 48 pools complete; samples per task %d to %d (median %d). Prior-run model seconds include %d call(s) stretched by host sleep; excluding them the pool used %.1f recorded model seconds. Prefill plus decode tokens: %d. Scoring: %d recorded programs, %.1f summed driver seconds over %d batches." % (
                   gen["complete_pools"], gen["samples_per_task"]["min"], gen["samples_per_task"]["max"], gen["samples_per_task"]["median"],
                   len(gen["prior_sleep_truncated_calls"]), gen["recorded_model_seconds_excluding_sleep"], gen["prefill_plus_decode_tokens"],
                   costs["recorded_program_runs"], costs["summed_completed_driver_seconds"], BATCHES), "",
               "Equal output-token ceilings are not equal compute: the pool re-prefills the prompt on every call, while reasoning decodes one long sequence. Pool-oracle coverage says whether any candidate passes; it is not reachable by a non-executing selector. Reference 657 stays invalid and unknown; anchors are reused exactly and not rescored. Final100, reserve78 and confirmation180 remain untouched.", "",
               "[Scoring workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/%s), source `%s`. %d imported raw files were audited without executing task code on the host." % (
                   audit["workflow_id"], audit["source_commit"], audit["raw_files_verified"]), ""]
    Path(path).write_text("\n".join(report), encoding="utf-8", newline="\n")


def analyze(workflow_id, source_commit, root=ROOT, out=None, config=None, artifacts=None, archive_dir=None, jobs=None,
            require_committed=True, report=None):
    root = Path(root)
    verified = scorer.verify_generation(root, require_committed=require_committed, out=out, config=config)
    out = Path(out or root / "runs" / verified["plan"]["run_id"])
    run_id = verified["plan"]["run_id"]
    artifacts = Path(artifacts or out / "scoring-artifacts")
    archive_dir = Path(archive_dir or root / "data/private/artifacts")
    require(all((artifacts / ("batch%d" % i) / "workflow.json").exists() for i in range(BATCHES)), "all_eight_artifacts_required")
    ids = verified["plan"]["task_ids"]
    rows, costs, invalid, archives = [], [], [], {}
    for index in range(BATCHES):
        folder = artifacts / ("batch%d" % index)
        archives[str(index)] = archive_audit(archive_dir / ("iid-pool-%s-%d.zip" % (workflow_id, index)), folder)
        batch, hidden = scorer.load_batch(out / "score-inputs", index)
        actual, cost, bad = audit_batch(folder, batch, hidden, run_id, workflow_id, source_commit)
        rows += actual
        costs.append(cost)
        invalid += bad
    require(sum(c["recorded_program_runs"] + bool(c["unresolved_active_program"]) for c in costs) <= TOTAL_PROGRAMS, "cumulative_program_budget")
    anchors = read(PARENT / "development-task-matrix.json")
    new_rows = [{"task_id": r["task_id"], "outcomes": r["outcomes"]} for r in rows]
    merged = merge_anchor(ids, anchors, new_rows)
    result = aggregate(ids, merged)
    generation = generation_summary(verified, out)
    matrix = task_matrix(ids, result["task_results"], rows, verified["decisions"], anchors)
    scoring_cost = {"batches": costs, "recorded_program_runs": sum(c["recorded_program_runs"] for c in costs),
                    "candidate_runs": sum(c["candidate_runs"] for c in costs), "unique_candidates": sum(c["unique_candidates"] for c in costs),
                    "summed_completed_driver_seconds": sum(c["driver_summary"]["driver_seconds"] for c in costs if c["driver_summary"]),
                    "batches_without_driver_summary": [c["batch_index"] for c in costs if not c["driver_summary"]],
                    "workflow_jobs": jobs_cost(Path(jobs or out / "scoring-jobs.json"), workflow_id, source_commit),
                    "anchor_program_runs": 0, "cached_invalid_reference_657_retries": 0, "paid_gpu_api_spend": 0}
    require(scoring_cost["summed_completed_driver_seconds"] <= TOTAL_DRIVER_SECONDS, "cumulative_driver_budget")
    audit = {"passed": True, "workflow_id": str(workflow_id), "source_commit": source_commit, "archives": archives,
             "raw_files_verified": sum(a["raw_file_count"] for a in archives.values()), "reference_invalid_or_unavailable": invalid,
             "classification_recomputed": True, "execution_order_checked": True, "scoring_rows_received": len(rows),
             "cached_anchor_scores_reused_exactly": True,
             "review": "Saved-record same-project audit; no generated/reference/test programs executed on host. Not an independent or tamper-proof review."}
    analysis = {"generation": generation, "aggregate": result, "all_scoring_rows_received": len(rows) == 48,
                "unscored_candidates": scoring_cost["unique_candidates"] - scoring_cost["candidate_runs"],
                "limitations": ["Adaptive exposed48; cached October15 anchors are not a new independent replication.",
                                "Equal output-token ceiling, not equal compute; reasoning was cap-starved at 4096 in the parent run.",
                                "Pool oracle is a coverage diagnostic, not a selected accuracy.",
                                "Anchors and pool differ in run date; runtime pins were checked at launch.",
                                "Bounds retain unknowns; bootstrap endpoint sensitivity does not establish coverage."]}
    for name, value in (("generation-summary.json", generation), ("development-analysis.json", analysis),
                        ("development-task-matrix.json", matrix), ("scoring-cost.json", scoring_cost), ("result-audit.json", audit)):
        save(out / name, value)
    if report:
        write_report(report, analysis, scoring_cost, audit)
    return analysis, scoring_cost, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workflow-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--archive-dir", type=Path)
    parser.add_argument("--jobs", type=Path)
    parser.add_argument("--report", action="store_true", help="write docs/iid-pool-results.md")
    args = parser.parse_args()
    analysis, cost, _ = analyze(args.workflow_id, args.source_commit, artifacts=args.artifacts, archive_dir=args.archive_dir,
                                jobs=args.jobs, report=ROOT / "docs/iid-pool-results.md" if args.report else None)
    agg = analysis["aggregate"]
    print(json.dumps({"audit_passed": True, "accuracy": {a: {k: v for k, v in r.items() if k != "role"} for a, r in agg["accuracy"].items()},
                      "contrasts": {n: {k: c[k] for k in ("role", "known_wins", "known_losses", "known_pairs", "paired_difference_bounds")}
                                    for n, c in agg["contrasts"].items()},
                      "recorded_program_runs": cost["recorded_program_runs"]}, indent=2))


if __name__ == "__main__":
    main()
