"""Saved-only cost/termination audit; no model, candidate or test execution."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from answer_budget_recovery import audit_seal

DEFAULT = ROOT / "runs/answer-budget-cost-audit-20261016/manifest.json"
ARMS = ("original", "no_trace", "reserved")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git_bytes(ref, name):
    return subprocess.check_output(["git", "-c", "safe.directory=" + ROOT.as_posix(),
                                    "show", ref + ":" + name], cwd=ROOT)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(manifest_path):
    manifest = read(manifest_path)
    require(manifest["schema_version"] == 1 and manifest["source_run"] == "bigcode-answer-budget-20261015", "scope_changed")
    for path in (manifest_path, Path(__file__).resolve()):
        name = path.relative_to(ROOT).as_posix()
        require(path.read_bytes() == git_bytes("HEAD", name), "not_committed:" + name)
    require(manifest["source_sha256"] == digest(Path(__file__).read_bytes()), "audit_source_changed")
    for name, expected in manifest["source_bindings"].items():
        path = (ROOT / name).resolve()
        require(path.is_relative_to(ROOT), "source_path_escape")
        require(digest(path.read_bytes()) == expected == digest(git_bytes(manifest["source_commit"], name)), "source_changed:" + name)
    verified = audit_seal(True)
    return manifest, verified


def summarize(calls, device_bytes):
    result = {"recorded_calls": len(calls), "tasks": len({r["task_id"] for r in calls})}
    for field in ("input_tokens", "output_tokens", "wall_seconds"):
        result[field] = sum(r[field] for r in calls)
    for field in ("cap_hit", "soft_time_limit_reached", "eos_seen"):
        result[field] = sum(bool(r[field]) for r in calls)
    result.update(max_output_tokens=max((r["output_tokens"] for r in calls), default=0),
                  max_allocated_bytes=max((r["peak_vram_bytes"] for r in calls), default=0),
                  allocator_peak_above_reported_device_count=sum(r["peak_vram_bytes"] > device_bytes for r in calls))
    result["termination_flag_combinations"] = dict(Counter(
        "cap=%d,soft=%d,eos=%d" % (r["cap_hit"], r["soft_time_limit_reached"], r["eos_seen"]) for r in calls))
    return result


def analyze(manifest, verified):
    run = ROOT / "runs" / manifest["source_run"]
    plan, choices = verified["plan"], verified["decisions"]
    new = [json.loads(line) for line in (run / "combined-generations.jsonl").read_text(encoding="utf-8").splitlines() if line]
    cache, prior, matrix = (read(run / name) for name in ("cached-generations.json", "development-analysis.json", "development-task-matrix.json"))
    require([r["task_id"] for r in matrix] == plan["task_ids"] and len(matrix) == 48, "cohort_changed")
    require(len(new) == 126 and len(cache) == 65, "call_count_changed")
    fields = ("task_id", "seed", "max_new_tokens", "input_tokens", "output_tokens", "wall_seconds",
              "peak_vram_bytes", "cap_hit", "soft_time_limit_reached", "eos_seen")
    calls = []
    for origin, source in (("cached", cache), ("new", new)):
        for index, row in enumerate(source):
            stage = {"reasoning": "original", "iid": "no_trace"}[row["arm"]] if origin == "cached" else row["stage"]
            item = {k: row[k] for k in fields}
            item.update(stage=stage, arm="reserved" if stage.startswith("reserved_") else stage, origin=origin,
                        session_origin="parent_cache" if origin == "cached" else ("original_session" if index < 31 else "recovery_session"))
            item["natural_close_seen"] = plan["close_id"] in row["output_ids"] if stage in ("original", "reserved_reason") else None
            if stage == "reserved_answer":
                item["closure_adaptation"] = "forced" if row["input_adaptation"]["injected_ids"] == plan["forced_suffix"] else "natural"
            calls.append(item)
    device = manifest["reported_device_total_mib"] * 1024 ** 2
    groups = {stage + "/" + origin: summarize([r for r in calls if (r["stage"], r["origin"]) == (stage, origin)], device)
              for stage, origin in sorted({(r["stage"], r["origin"]) for r in calls})}
    no_trace = [r for r in calls if r["stage"] == "no_trace"]
    answer_seeds = {r["task_id"]: r["seed"] for r in read(run / "plan.json")["schedule"] if r["stage"] == "reserved_answer"}
    by_task = [{"task_id": t["task_id"], "calls": [r for r in calls if r["task_id"] == t["task_id"]],
                "unchanged_scored_arms": t["arms"], "interrupted_reserved_answer": t["task_id"] == "BigCodeBench/509"} for t in matrix]
    eligibility = {}
    for arm in ARMS:
        selected = [d for d in choices if d["arm"] == arm]
        eligibility[arm] = {"selected": sum(d["code"] is not None for d in selected),
                           "generation_complete": sum(d["generation_complete"] for d in selected),
                           "reasons": dict(Counter(d["selection"]["reason"] if d["selection"] else "generation_incomplete" for d in selected))}
        require(eligibility[arm]["selected"] == prior["generation"]["arms"][arm]["selected_answers"], "prior_selection_disagrees")
    require(sum(r["output_tokens"] for r in new) == prior["generation"]["observed_new_output_tokens"], "prior_token_sum_disagrees")
    groups_all = {arm: summarize([r for r in calls if r["arm"] == arm], device) for arm in ARMS}
    summary = {"schema_version": 1, "source_run": manifest["source_run"], "source_commit": manifest["source_commit"],
               "source_bindings": manifest["source_bindings"], "tasks": 48, "new_model_calls": 0, "new_program_executions": 0,
               "new_hidden_data_access": False, "groups": groups, "arms": groups_all, "eligibility": eligibility,
               "no_trace_observation": {"tasks": len(no_trace), "max_output_tokens": max(r["output_tokens"] for r in no_trace),
                   "above_1024": sum(r["output_tokens"] > 1024 for r in no_trace),
                   "answer_seed_matches": sum(r["seed"] == answer_seeds[r["task_id"]] for r in no_trace)},
               "reserved_closure": {"natural_prefixes": sum(r["natural_close_seen"] for r in calls if r["stage"] == "reserved_reason"),
                   "observed_answer_adaptations": dict(Counter(r["closure_adaptation"] for r in calls if r["stage"] == "reserved_answer"))},
               "prior_cost_accounting": prior["generation"], "reported_device_total_mib": manifest["reported_device_total_mib"],
               "memory_metric": "torch.cuda.max_memory_allocated, not physical residency; exceeding reported device bytes does not diagnose spill or OOM",
               "limitations": ["No new accuracy estimate, model generation, scoring, protected-set access or counterfactual replay.",
                   "Stop flags may co-occur; they describe recorded termination, not exclusive causal stop reasons.",
                   "Cached versus fresh original calls differ in task identities AND dates/runtime; latency is not a randomized contrast.",
                   "All no-trace outputs <=1024 would show a nonbinding cap in these saved trajectories only, not prove a new run identical.",
                   "One lost reserved answer retains unknown runtime and output bounds; allocator peaks do not establish memory residency.",
                   "Stage2 prefill, delimiter forcing and seed reset remain bundled; closure groups are descriptive."]}
    return summary, by_task


def report(s):
    text = ["# Answer-budget cost and termination audit", "", "Saved-only audit of the completed October15 experiment on the same48 exposed development tasks. No new model calls or scoring; existing accuracy and unknowns are unchanged.", "",
            "| Stage/source | Calls | Input tokens | Output tokens | Model seconds | Cap flags | Soft flags | EOS flags | Max allocator GiB |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for key, g in s["groups"].items():
        text.append("| %s | %d | %d | %d | %.3f | %d | %d | %d | %.3f |" %
                    (key, g["recorded_calls"], g["input_tokens"], g["output_tokens"], g["wall_seconds"], g["cap_hit"], g["soft_time_limit_reached"], g["eos_seen"], g["max_allocated_bytes"] / 1024 ** 3))
    n, c = s["no_trace_observation"], s["prior_cost_accounting"]
    text += ["", "| Arm, all shared and new records | Recorded calls | Input tokens | Output tokens | Recorded model seconds |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for arm in ARMS:
        g = s["arms"][arm]
        text.append("| %s | %d | %d | %d | %.3f |" % (arm, g["recorded_calls"], g["input_tokens"], g["output_tokens"], g["wall_seconds"]))
    reserved, control = s["arms"]["reserved"], s["arms"]["no_trace"]
    lower, upper = [reserved["output_tokens"] + x for x in c["unrecorded_interrupted_output_token_bounds"]]
    text += ["", "Reserved output is%d..%d tokens including the lost-call bounds, versus%d no-trace tokens: a%.3f..%.3f output-token ratio. Recorded model-call seconds have ratio%.3f; this excludes unknown lost-call runtime and mixes cached/new dates and task groups, so it is neither complete runtime nor a causal latency comparison." %
             (lower, upper, control["output_tokens"], lower / control["output_tokens"], upper / control["output_tokens"], reserved["wall_seconds"] / control["wall_seconds"]),
             "", "Termination flags can overlap. Model seconds sum recorded calls and exclude the lost call's unknown runtime; cached observations are shared evidence, not new replications.",
             "", "All%d no-trace outputs are at most%d tokens; %d exceed1024 and %d reuse the reserved-answer seed. The observed4096 cap was not binding below1024; changing the seed would still create a new stochastic sample, not isolate budget alone." % (n["tasks"], n["max_output_tokens"], n["above_1024"], n["answer_seed_matches"]),
             "", "The16 fresh original calls and32 cached original calls involve different task identities and dates/runtime conditions. Their stop/latency differences do not identify a causal runtime effect. Reserved prefixes and answers are separate stages; repeated input tokens remain charged.",
             "", "New recorded output:%d; interrupted output bounds:%s; all new output bounds:%s. Lost-call input:%d tokens; its model runtime remains unknown. Cached output:%d additional shared tokens; excluded parent451 tokens remain charged to the parent." %
             (c["observed_new_output_tokens"], c["unrecorded_interrupted_output_token_bounds"], c["new_output_token_bounds"], c["interrupted_input_tokens"], c["cached_output_tokens"]),
             "", "Original-start to generation-end elapsed time including interruption/recovery is%.3fs, within the frozen28800s absolute budget. This elapsed time is not GPU-active time or Actions billing." % c["elapsed_seconds_charged_including_downtime"],
             "", "The GPU capacity reference is%dMiB. Allocator maxima are not measurements of physical residency; values above this reference establish neither shared-memory spill nor OOM. No host-memory/driver diagnosis is inferred." % s["reported_device_total_mib"],
             "", "Selected answers remain original%d/48, no_trace%d/48 and reserved%d/48. All48 tasks and prior unknowns remain in the saved per-task table; no task, retry or replacement was selected from these diagnostics." % tuple(s["eligibility"][a]["selected"] for a in ARMS),
             "", "Next decision: do not prioritize a standalone no_trace1024 cap/seed rerun. A separately frozen saved-prefix versus length-matched filler comparison with a paired empty-trace anchor could probe supplied text; it would not match serial compute or establish faithfulness by itself.", ""]
    return "\n".join(text)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--manifest", type=Path, default=DEFAULT)
    args = parser.parse_args(); manifest_path = args.manifest.resolve()
    targets = (manifest_path.parent / "summary.json", manifest_path.parent / "by-task.json", ROOT / "docs/answer-budget-cost-audit.md")
    require(not any(p.exists() for p in targets), "audit_outputs_exist_no_overwrite")
    manifest, verified = verify(manifest_path); summary, by_task = analyze(manifest, verified)
    for path, value in zip(targets[:2], (summary, by_task)):
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    with targets[2].open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(report(summary))
    print(json.dumps({"tasks": 48, "new_calls": 0, "groups": len(summary["groups"]), "output": str(targets[0])}))


if __name__ == "__main__":
    main()

