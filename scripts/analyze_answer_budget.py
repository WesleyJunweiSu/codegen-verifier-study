"""Audit saved three-arm evidence. Never execute task programs or model calls.

Run only after the selection seal and all four first-attempt artifacts exist.
Missing scoring rows stay unknown; incomplete jobs are not silently retried.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from verifier_study.answer_budget_scoring import ARMS, aggregate
from bigcode_selected_scorer import candidate_outcome, valid_pass

RUN = ROOT / "runs/bigcode-answer-budget-20261015"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line] if path.exists() else []


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def archive_audit(archive_path, folder):
    """Compare imported bytes with the original archive, without extracting it."""
    hashes = {}
    with zipfile.ZipFile(archive_path) as archive:
        for item in archive.infolist():
            if item.is_dir():
                continue
            name = PurePosixPath(item.filename)
            require(not name.is_absolute() and ".." not in name.parts and "\\" not in item.filename and ":" not in item.filename, "unsafe_archive_path")
            require(item.filename not in hashes, "duplicate_archive_member")
            raw = archive.read(item)
            digest = hashlib.sha256(raw).hexdigest()
            require(sha(folder / item.filename) == digest, "imported_file_changed:" + item.filename)
            hashes[item.filename] = digest
    # workflow.json is the import tool's provenance record, not an archive member.
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    require(actual == set(hashes) | {"workflow.json"}, "unexpected_imported_files")
    return {"archive_sha256": sha(archive_path), "raw_file_count": len(hashes), "files_sha256": hashes}


def audit_isolation(folder):
    containers = read(folder / "container-inspect.json")
    require(len(containers) == 1, "container_count")
    container = containers[0]
    host = container["HostConfig"]
    require(host["NetworkMode"] == "none" and host["ReadonlyRootfs"], "filesystem_or_network_isolation")
    require(host["CapDrop"] == ["ALL"] and "no-new-privileges" in host["SecurityOpt"], "capability_isolation")
    require(host["Memory"] == host["MemorySwap"] == 3 * 1024 ** 3, "memory_limit")
    require(host["NanoCpus"] == 2 * 10 ** 9 and host["PidsLimit"] == 128, "cpu_or_pid_limit")
    require(container["Config"]["User"] == "65534:65534", "container_user")
    require(not host["Privileged"], "privileged_container")
    mounts = {m["Destination"]: m for m in container["Mounts"]}
    require("/inputs" in mounts and mounts["/inputs"]["RW"] is False, "input_mount_not_readonly")
    require(set(mounts) <= {"/inputs", "/output"}, "unexpected_mount")


def audit_batch(folder, batch, decisions, hidden, workflow_id, source_commit):
    """Reclassify raw native records against sealed decisions; no execution."""
    index = batch["batch_index"]
    metadata = read(folder / "job-metadata.json")
    imported = read(folder / "workflow.json")
    require(str(imported["workflow_id"]) == str(workflow_id) and imported["source_commit"] == source_commit, "import_provenance")
    require(metadata["GITHUB_SHA"] == source_commit and metadata["GITHUB_RUN_ATTEMPT"] == "1", "job_source_or_attempt")
    require(str(metadata["GITHUB_RUN_ID"]) == str(workflow_id), "job_workflow_id")
    require(metadata["GITHUB_REPOSITORY"] == "WesleyJunweiSu/codegen-verifier-study", "job_repository")
    require(metadata["GITHUB_WORKFLOW_REF"].split("@", 1)[0].endswith("/.github/workflows/answer-budget-score.yml"), "job_workflow_file")
    require(metadata["INPUT_RUN"] == RUN.name, "job_input_run")
    score_dir = folder / "scores"
    rows = lines(score_dir / "task-results.jsonl")
    expected = [t["task_id"] for t in batch["tasks"]]
    require([r["task_id"] for r in rows] == expected[:len(rows)], "scoring_task_order")
    program_paths = list(score_dir.glob("program-*.json"))
    programs = {int(p.stem.split("-")[-1]): read(p) for p in program_paths}
    require(len(program_paths) == len(programs), "duplicate_program_index")
    require(list(sorted(programs)) == list(range(1, len(programs) + 1)) and len(programs) <= 48, "program_journal_sequence_or_budget")
    active = read(score_dir / "active-program.json") if (score_dir / "active-program.json").exists() else None
    if active:
        require(active["program_index"] == len(programs) + 1 and len(programs) < 48, "active_program_journal")
    if rows or programs or (folder / "runtime.json").exists():
        audit_isolation(folder)
        runtime = read(folder / "runtime.json")
        require(runtime["batch_index"] == index and runtime["max_attempts"] == 1 and runtime["driver_seconds"] == 3300, "runtime_budget")
        require(runtime["isolation"] == {"uid": 65534, "cap_effective": "0000000000000000", "no_new_privileges": "1"}, "runtime_isolation")
        require(not read(folder / "pin-audit.json")["mismatches"], "package_pin_mismatch")
    hidden_by_id = {r["task_id"]: r for r in hidden}
    require(len({(p["task_id"], p["arm"]) for p in programs.values()}) == len(programs), "repeated_program_key")
    for number, program in programs.items():
        require(program["program_index"] == number and program["task_id"] in expected, "program_identity")
        tid, arm = program["task_id"], program["arm"]
        require(arm in ("reference",) + ARMS, "program_arm")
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
        require(set(row["outcomes"]) == set(ARMS) and set(row["reasons"]) == set(ARMS), "result_arm_keys")
        reference = row["programs"]["reference"]
        for arm in ARMS:
            choice = decisions[row["task_id"], arm]
            outcome = candidate_outcome(reference, row["programs"].get(arm), choice["generation_complete"], choice["code"] is not None)
            require(outcome == {"outcome": row["outcomes"][arm], "reason": row["reasons"][arm]}, "classification_mismatch")
        for arm, value in row["programs"].items():
            if "program_index" in value:
                require(value == programs[value["program_index"]] and value["arm"] == arm and value["task_id"] == row["task_id"], "program_journal_mismatch")
                require(value["program_index"] not in referenced, "duplicate_program_reference")
                referenced.add(value["program_index"])
        if not valid_pass(reference):
            invalid.append({"task_id": row["task_id"], "raw_status": reference.get("raw_status"), "raw_details": reference.get("raw_details"), "suite_counts": reference.get("suite_counts"), "child_validity": reference.get("child_validity"), "attribution": "Reference/evaluator outcome invalid or unavailable; all arms unknown, no model-error attribution."})
    summary = read(score_dir / "summary.json") if (score_dir / "summary.json").exists() else None
    if summary:
        require(summary["batch_index"] == index and summary["program_runs"] == len(programs) and summary["task_count"] == len(rows) == 12, "batch_summary_counts")
        require(summary["max_attempts"] == 1 and 0 <= summary["driver_seconds"] <= 3300, "batch_summary_budget")
        require(not active and referenced == set(programs), "completed_batch_unresolved_program")
    def exit_value(name):
        return (folder / name).read_text().strip() if (folder / name).exists() else None
    cost = {"batch_index": index, "recorded_program_runs": len(programs), "unresolved_active_program": active,
            "driver_summary": summary, "recorded_program_seconds": sum(p["driver_program_seconds"] for p in programs.values()),
            "unattached_program_records": sorted(set(programs) - referenced), "build_exit": exit_value("build-exit-code.txt"), "container_exit": exit_value("run-exit-code.txt")}
    return rows, cost, invalid


def generation_summary(verified):
    plan = verified["plan"]
    decisions = {(d["task_id"], d["arm"]): d for d in verified["decisions"]}
    new = lines(RUN / "combined-generations.jsonl")
    first = lines(RUN / "generations.jsonl")
    cache = read(RUN / "cached-generations.json")
    review = read(RUN / "recovery-01/recovery-review.json")
    session = lines(RUN / "recovery-01/sessions.jsonl")[0]
    seal = read(RUN / "decision-freeze.json")
    require(len(first) == 31 and len(cache) == 65 and sum(r["output_tokens"] for r in cache) == 136070, "checkpoint_cache_cost")
    generation = {"enrolled_tasks": 48, "status": seal["status"], "recorded_new_calls": len(new), "interrupted_calls": 1,
        "new_attempted_calls": len(new) + 1, "original_attempt_recorded_calls": len(first), "recovery_recorded_calls": len(new) - len(first),
        "cached_calls": len(cache), "cached_output_tokens": 136070, "observed_new_output_tokens": sum(r["output_tokens"] for r in new),
        "unrecorded_interrupted_output_token_bounds": review["lost_output_token_bounds"], "interrupted_input_tokens": review["lost_input_tokens"],
        "observed_new_input_tokens": sum(r["input_tokens"] for r in new), "recorded_new_model_seconds": sum(r["wall_seconds"] for r in new),
        "interrupted_call_model_seconds": None, "recovery_session_seconds": session["wall_seconds"], "absolute_deadline_utc": review["absolute_deadline_utc"],
        "elapsed_seconds_charged_including_downtime": (datetime.fromisoformat(session["generation_finished_utc"]) - datetime.fromisoformat(read(RUN / "session-active.json")["started_utc"])).total_seconds(),
        "arms": {}, "cost_note": "All attempts charged, including failed and truncated outputs; lost output bounded0..1024, exact runtime unknown. Cached control cost separate; previous excluded451-token call remains charged to parent. Calendar downtime consumes original eight-hour ceiling. No paid GPU/API; Actions dollars unmeasured."}
    generation["new_output_token_bounds"] = [generation["observed_new_output_tokens"] + k for k in review["lost_output_token_bounds"]]
    generation["all_source_output_token_bounds"] = [x + 136070 for x in generation["new_output_token_bounds"]]
    for arm in ARMS:
        cached = [r for r in cache if r["arm"] == {"original": "reasoning", "no_trace": "iid"}.get(arm)]
        rows = [r for r in new if ("reserved" if r["stage"].startswith("reserved_") else r["stage"]) == arm]
        choices = [decisions[t, arm] for t in plan["task_ids"]]
        generation["arms"][arm] = {"cached_calls": len(cached), "new_recorded_calls": len(rows), "interrupted_calls": int(arm == "reserved"),
            "cached_input_tokens": sum(r["input_tokens"] for r in cached), "cached_output_tokens": sum(r["output_tokens"] for r in cached),
            "cached_model_seconds": sum(r["wall_seconds"] for r in cached), "new_recorded_input_tokens": sum(r["input_tokens"] for r in rows),
            "new_recorded_output_tokens": sum(r["output_tokens"] for r in rows), "new_recorded_model_seconds": sum(r["wall_seconds"] for r in rows),
            "peak_vram_bytes": max((r["peak_vram_bytes"] for r in cached + rows), default=None),
            "selected_answers": sum(d["code"] is not None for d in choices), "generation_complete_tasks": sum(d["generation_complete"] for d in choices),
            "selection_reasons": dict(Counter(d["selection"]["reason"] if d["selection"] else "generation_incomplete" for d in choices)),
            "new_cap_hits": sum(r["cap_hit"] for r in rows), "new_soft_wall_stops": sum(r["soft_time_limit_reached"] for r in rows)}
    prefixes = [r for r in new if r["stage"] == "reserved_reason"]
    answers = [r for r in new if r["stage"] == "reserved_answer"]
    generation["reserved_stages"] = {"prefix_calls": len(prefixes), "natural_closures": sum(plan["close_id"] in r["output_ids"] for r in prefixes),
        "answer_calls": len(answers), "forced_closure_answers": sum(r["input_adaptation"]["injected_ids"] == plan["forced_suffix"] for r in answers),
        "injected_input_tokens": sum(len(r["input_adaptation"]["injected_ids"]) for r in answers),
        "removed_terminal_eos_tokens": sum(len(r["input_adaptation"]["removed_terminal_eos_ids"]) for r in answers),
        "prefix_output_tokens": sum(r["output_tokens"] for r in prefixes), "recorded_answer_output_tokens": sum(r["output_tokens"] for r in answers)}
    return generation


def jobs_cost(path, workflow_id, source_commit):
    if not path.exists():
        return {"available": False, "reason": "No saved GitHub jobs response; do not infer billed cost from driver time."}
    response = read(path)
    jobs = response["jobs"] if isinstance(response, dict) else response
    require(len(jobs) == 4, "unexpected_job_count")
    result = []
    for job in jobs:
        require(str(job["run_id"]) == str(workflow_id) and job["head_sha"] == source_commit, "jobs_snapshot_source")
        require(job["status"] == "completed", "jobs_not_completed")
        def seconds(start, end):
            return (datetime.fromisoformat(end.replace("Z", "+00:00")) - datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds() if start and end else None
        result.append({"job_id": job["id"], "conclusion": job["conclusion"], "span_seconds": seconds(job.get("started_at"), job.get("completed_at")),
            "steps": [{"name": s["name"], "conclusion": s["conclusion"], "span_seconds": seconds(s.get("started_at"), s.get("completed_at"))} for s in job.get("steps", [])]})
    return {"available": True, "jobs": result, "summed_job_span_seconds": sum(j["span_seconds"] for j in result if j["span_seconds"] is not None),
        "note": "Sum of parallel job spans, not elapsed wall time or billed minutes; dollar cost unmeasured."}


def write_report(path, analysis, cost, audit):
    """Render only audited actual evidence; no predicted or substituted results."""
    paired, gen = analysis["aggregate"], analysis["generation"]
    pct = lambda x: "%.2f" % (100 * x)
    bounds = lambda values: "[%s, %s]" % tuple(pct(v) for v in values)
    text = ["# Answer budget reservation: external development results", "",
        "This is an adaptive comparison on the same48 previously exposed BigCodeBench-Hard v0.1.4 development tasks with Qwen3-4B BF16. It is not an independent replication or a compute-matched comparison. Final100 and MBPP reserve78 remain protected.", "",
        "The intervention reserves3072 generated tokens for a reasoning prefix and1024 for an answer continuation; controls are original thinking and single-shot no-trace, each capped4096. Prefix re-prefill, an injected closing delimiter when needed, and stage2 RNG reset are bundled treatment factors.", "",
        "| Arm | Success | Failure | Unknown | Full48 accuracy bounds (%) | Selected answers |",
        "| --- | ---: | ---: | ---: | --- | ---: |"]
    for arm in ARMS:
        a = paired["accuracy"][arm]
        text.append("| %s | %d | %d | %d | %s | %d |" % (arm, a["success"], a["failure"], a["unknown"], bounds(a["bounds"]), gen["arms"][arm]["selected_answers"]))
    text += ["", "Bounds retain every enrolled task and allow each unknown outcome to be either correct or incorrect. They are identification bounds, not confidence intervals; unknowns are not silently counted as failures."]
    for name, c in paired["contrasts"].items():
        text += ["", "## %s: reserved versus %s" % (c["role"].capitalize(), c["matrix_columns"]), "",
            "There are%d known wins and%d known losses across%d pairs with both outcomes observed. The full48 paired accuracy-difference bounds are%s percentage points." % (c["known_wins"], c["known_losses"], c["known_pairs"], bounds(c["paired_difference_bounds"])), "",
            "Rows are reserved outcomes; columns are%s outcomes." % c["matrix_columns"], "",
            "| Reserved outcome | Control success | Control failure | Control unknown |", "| --- | ---: | ---: | ---: |"]
        for state in ("success", "failure", "unknown"):
            m = c["matrix"][state]
            text.append("| %s | %d | %d | %d |" % (state, m["success"], m["failure"], m["unknown"]))
        lower, upper = c["paired_difference_bounds"]
        if lower > 0:
            wording = "The observed development gain remains positive for every assignment of the retained unknown outcomes. This does not establish generalization or a pure mechanism effect."
        elif upper < 0:
            wording = "The observed development regression remains negative for every assignment of the retained unknown outcomes. This is not a general refutation beyond this cohort and intervention."
        else:
            wording = "The missingness bounds include zero, so a positive full-cohort difference is not established. The known-pair win/loss counts remain descriptive."
        text += ["", wording, "", "Frozen paired task bootstrap:10000 draws, seed20261015. Lower-endpoint95%% sensitivity%s pp; upper-endpoint95%% sensitivity%s pp. These endpoint intervals do not establish confidence-set coverage under unknown outcomes." % (bounds(c["bootstrap"]["lower_endpoint_95"]), bounds(c["bootstrap"]["upper_endpoint_95"]))]
    text += ["", "## Execution and costs", "",
        "Generation status:%s. There are%d recorded new calls plus one interrupted reserved-answer attempt. Original31 records remain immutable; recovery adds%d records without retrying BigCodeBench/509. Its reserved outcome remains unknown unless invalid reference independently makes all arms unknown." % (gen["status"], gen["recorded_new_calls"], gen["recovery_recorded_calls"]), "",
        "Observed new output:%d tokens; lost-call output is bounded0..1024, giving%d..%d new output tokens. Recorded new inputs:%d tokens, plus3610 inputs charged for the interrupted call. The65 reused controls consumed136070 output tokens; cached cost is additional shared evidence, not free or a new replication. The prior excluded451-token parent call stays charged to the parent run." % (gen["observed_new_output_tokens"], *gen["new_output_token_bounds"], gen["observed_new_input_tokens"]), "",
        "Recorded new model time:%.3f seconds; interrupted-call runtime is unobserved. Recovery session:%.3f seconds. Original-start-to-generation-end elapsed time including downtime:%.3f seconds, within the unchanged absolute eight-hour deadline. Native scoring recorded%d programs, with%.3f seconds across completed driver summaries; incomplete batches:%s. These sums are not billed wall time. No paid GPU/API was used; Actions dollar charges were not measured." % (gen["recorded_new_model_seconds"], gen["recovery_session_seconds"], gen["elapsed_seconds_charged_including_downtime"], cost["recorded_program_runs"], cost["summed_completed_driver_seconds"], cost["batches_without_driver_summary"]), "",
        "Reserved prefixes:%d recorded,%d natural closures; answer continuations:%d, of which%d used forced closure. Completion subgroups are descriptive and cannot establish a content/faithfulness mechanism." % (gen["reserved_stages"]["prefix_calls"], gen["reserved_stages"]["natural_closures"], gen["reserved_stages"]["answer_calls"], gen["reserved_stages"]["forced_closure_answers"]), "",
        "## Evidence and limits", "",
        "All four artifact archives were checked against%d imported raw files. Candidate/reference/test hashes, source commit, first-attempt job metadata, isolated container settings, package-pin audit and outcome classifications were checked from saved records. No task program was executed on the host. The same-project audit and diagnostic observer are not independent or adversarially tamper-proof." % audit["raw_files_verified"], "",
        "[Scoring workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/%s), source`%s`. Full per-task outcomes and costs are in`runs/%s/development-task-matrix.json`,`development-analysis.json`,`scoring-cost.json` and`result-audit.json`." % (audit["workflow_id"], audit["source_commit"], RUN.name), "",
        "The2024 benchmark is not established contamination-free. Cached and new latencies come from different dates. Single-shot no-trace is not best-of-N; the planned equal-budget independent-sampling question remains unresolved. No protected evaluation is released by this result.", ""]
    Path(path).write_text("\n".join(text), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--artifacts", type=Path, default=RUN / "scoring-artifacts")
    parser.add_argument("--archive-dir", type=Path, default=ROOT / "data/private/artifacts")
    parser.add_argument("--jobs", type=Path, default=RUN / "scoring-jobs.json")
    parser.add_argument("--report", action="store_true", help="Write docs/answer-budget-results.md from audited actual results")
    args = parser.parse_args()
    from answer_budget_recovery import audit_seal
    from answer_budget_real_score import validate, load_batch
    verified = audit_seal(require_committed=True)
    require(all((args.artifacts / ("batch%d" % i) / "workflow.json").exists() for i in range(4)), "all_four_artifacts_required")
    # Only now inspect the sealed payload, solely to verify native record hashes.
    validate(ROOT)
    decisions = {(d["task_id"], d["arm"]): d for d in verified["decisions"]}
    rows, costs, invalid, archives = [], [], [], {}
    for index in range(4):
        folder = args.artifacts / ("batch%d" % index)
        archive = args.archive_dir / ("answer-budget-%s-%d.zip" % (args.workflow_id, index))
        archives[str(index)] = archive_audit(archive, folder)
        batch, hidden = load_batch(RUN / "score-inputs", index)
        actual, cost, invalid_rows = audit_batch(folder, batch, decisions, hidden, args.workflow_id, args.source_commit)
        rows.extend(actual); costs.append(cost); invalid.extend(invalid_rows)
    require(sum(c["recorded_program_runs"] + bool(c["unresolved_active_program"]) for c in costs) <= 192, "cumulative_program_budget")
    gen = generation_summary(verified)
    paired = aggregate(verified["plan"]["task_ids"], [{"task_id": r["task_id"], "outcomes": r["outcomes"]} for r in rows])
    bytask = {r["task_id"]: r for r in rows}
    matrix = []
    for tid in verified["plan"]["task_ids"]:
        result = bytask.get(tid)
        entry = {"task_id": tid, "arms": {}}
        for arm in ARMS:
            choice = decisions[tid, arm]
            entry["arms"][arm] = {"outcome": result["outcomes"][arm] if result else "unknown", "reason": result["reasons"][arm] if result else "scoring_row_absent",
                "source": choice["source"], "selected": choice["code"] is not None, "generation_complete": choice["generation_complete"],
                "selection_reason": choice["selection"]["reason"] if choice["selection"] else "generation_incomplete"}
        matrix.append(entry)
    reason_counts = {a: dict(Counter(r["arms"][a]["reason"] for r in matrix)) for a in ARMS}
    cost = {"batches": costs, "recorded_program_runs": sum(c["recorded_program_runs"] for c in costs),
        "summed_completed_driver_seconds": sum(c["driver_summary"]["driver_seconds"] for c in costs if c["driver_summary"]),
        "batches_without_driver_summary": [c["batch_index"] for c in costs if not c["driver_summary"]],
        "workflow_jobs": jobs_cost(args.jobs, args.workflow_id, args.source_commit), "paid_gpu_api_spend": 0, "actions_dollar_cost": None}
    audit = {"passed": True, "workflow_id": args.workflow_id, "source_commit": args.source_commit, "archives": archives,
        "raw_files_verified": sum(a["raw_file_count"] for a in archives.values()), "reference_invalid_or_unavailable": invalid,
        "generation_and_scores_consistent": True, "classification_recomputed": True, "scoring_rows_received": len(rows),
        "review": "Saved-record, same-project audit; no generated/reference/test program executed on host. Missing outputs remain unknown. Native observer not adversarially tamper-proof."}
    analysis = {"generation": gen, "aggregate": paired, "outcome_reasons": reason_counts, "all_scoring_rows_received": len(rows) == 48,
        "contrasts": {name: {"known_pair_net_successes": c["known_wins"] - c["known_losses"], "full48_gain_robust_to_unknown_outcomes": c["paired_difference_bounds"][0] > 0,
            "interpretation": "Descriptive adaptive-development contrast only; no independent replication, compute-matched or pure mechanism claim."} for name, c in paired["contrasts"].items()},
        "limitations": ["Same48 adaptively exposed development tasks and one model; final100/reserve78 untouched.", "65 cached control calls are shared evidence, not new independent replications.",
            "Lost BigCodeBench/509 reserved answer retained as incomplete/unknown, no retry, unobserved output charged0..1024.", "Stage2 re-prefill, forced closure and RNG reset are bundled treatment components.",
            "Equal maximum output budgets do not match realized compute; single-shot no_trace is not best-of-N.", "Reference or infrastructure invalidity causes unknowns; endpoint bootstrap sensitivity is not a coverage-guaranteed interval."]}
    for name, value in (("generation-summary.json", gen), ("development-analysis.json", analysis), ("development-task-matrix.json", matrix), ("scoring-cost.json", cost), ("result-audit.json", audit)):
        save(RUN / name, value)
    if args.report:
        write_report(ROOT / "docs/answer-budget-results.md", analysis, cost, audit)
    print(json.dumps({"audit_passed": True, "accuracy": paired["accuracy"], "contrasts": paired["contrasts"], "recorded_program_runs": cost["recorded_program_runs"], "new_output_token_bounds": gen["new_output_token_bounds"]}, indent=2))


if __name__ == "__main__":
    main()
