"""Scoring and analysis for the 8192 comparison (card: runs/bigcode-cap8192-20261022).

export   cloud, after the last session closes: replay every session, freeze the final
         decisions and pool manifest, and pack eight payloads. Hidden rows are the
         hash-bound c1 payload rows for the same 48 tasks; no dataset access.
run      inside the restricted scorer container: the frozen iid_pool_score.score_batch on
         one payload (references and selected programs first, then new pool programs).
analyze  in the workflow after all batches: join states, keep unknowns, write the
         frozen contrasts and the report. Programs already scored for c1 reuse their c1
         state for the oracle diagnostic only.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src").exists():
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
import iid_pool_score as c1score  # noqa: E402
from verifier_study.bigcode_budget import digest  # noqa: E402
from verifier_study.iid_pool_scoring import (BATCHES, DRIVER_SECONDS, INVALID_REFERENCE, MAX_PROGRAM_RUNS,  # noqa: E402
                                             SELECTORS, TASKS_PER_BATCH)

BASE = "runs/bigcode-cap8192-20261022"
C1 = "runs/bigcode-iid-pool-20261018-c1"
OCT15 = "runs/bigcode-answer-budget-20261015"
WORKFLOW = "cap8192-score.yml"
REASONING = "reasoning8192"
ARMS = ("original", "no_trace", "reserved", "s2_4096", "pool_oracle_4096",
        REASONING, "s1_first_eligible", "s2_ast_cluster", "s3_seeded_random", "pool_oracle")
# Rows minus columns; the first is the card's primary estimand.
CONTRASTS = ((REASONING, "s2_ast_cluster", "primary"),
             (REASONING, "original", "secondary"),
             ("s2_ast_cluster", "s2_4096", "secondary"),
             (REASONING, "reserved", "secondary"),
             (REASONING, "s1_first_eligible", "secondary"),
             (REASONING, "s3_seeded_random", "secondary"),
             ("s2_ast_cluster", "no_trace", "exploratory"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def code_sha(code):
    return hashlib.sha256(code.encode()).hexdigest()


def final_state(root=ROOT):
    """Replay every session; the last must be closed. Returns task ids, c1 rows, extension rows, sessions."""
    import cap8192 as gen
    root = Path(root)
    n = 0
    while n < gen.CFG["limits"]["max_sessions"] and gen.started(gen.session_dir(n + 1, root)):
        n += 1
    for later in range(n + 1, gen.CFG["limits"]["max_sessions"] + 1):
        if gen.started(gen.session_dir(later, root)):
            raise ValueError("session_gap_before_s%d" % later)  # a prepared, never-started session is skipped
    if n == 0:
        raise ValueError("no_session")
    ids = gen.task_ids(root)
    c1 = gen.c1_rows(root)
    extension, sessions = gen._earlier_sessions(n + 1, ids, c1, root)
    return ids, c1, extension, sessions


def c1_states(root=ROOT):
    states = {}
    for path in sorted((Path(root) / C1 / "scoring-artifacts").glob("batch*/scores/task-results.jsonl")):
        for raw in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(raw)
            states[row["task_id"]] = row["candidate_states"]
    if len(states) != 48:
        raise ValueError("c1_states_incomplete")
    return states


def enrollment(ids, entry_points, chosen, manifest, scored):
    """Eight batches in the c1 layout; per task the selected programs, then pool programs c1 left unclassified.

    scored: task -> code hashes with a known c1 state; those are reused for the oracle only.
    """
    bykey = {(d["task_id"], d["selector"]): d for d in chosen}
    result = []
    for index in range(BATCHES):
        tasks = []
        for tid in ids[index * TASKS_PER_BATCH:(index + 1) * TASKS_PER_BATCH]:
            unique = {}

            def add(code, name=None):
                h = code_sha(code)
                item = unique.setdefault(h, {"code_sha256": h, "code": code, "call_indexes": [], "selected_by": []})
                if name:
                    item["selected_by"].append(name)
                return item
            selected = {}
            for name in (REASONING,) + SELECTORS:
                d = bykey[tid, name]
                selected[name] = {"status": d["status"], "code_sha256": None if d["code"] is None else code_sha(d["code"])}
                if d["code"] is not None:
                    add(d["code"], name)
            for item in manifest:
                if item["task_id"] == tid:
                    if item["code_sha256"] in unique or item["code_sha256"] not in scored.get(tid, {}):
                        add(item["code"])["call_indexes"].append(item["call_index"])
            candidates = sorted(unique.values(), key=lambda c: (not c["selected_by"], c["call_indexes"][:1] or [-1]))
            complete = {bykey[tid, s]["pool_complete"] for s in SELECTORS}
            tasks.append({"task_id": tid, "entry_point": entry_points[tid], "pool_complete": complete.pop(),
                          "pool_lost_calls": bykey[tid, SELECTORS[0]]["pool_lost_calls"],
                          "selected": {s: selected[s] for s in SELECTORS}, "reasoning": selected[REASONING],
                          "candidates": candidates, "preserve_invalid_reference": tid == INVALID_REFERENCE})
        result.append({"batch_index": index, "tasks": tasks, "driver_seconds": DRIVER_SECONDS,
                       "max_program_runs": MAX_PROGRAM_RUNS, "max_attempts": 1})
    return result


def export(root=ROOT):
    import cap8192 as gen
    from verifier_study.cap8192 import decisions, pool_manifest
    root = Path(root)
    base = root / BASE
    target = base / "score-inputs"
    if target.exists() or (base / "final-decisions.json").exists():
        raise ValueError("export_exists_no_automatic_retry")
    ids, c1, extension, sessions = final_state(root)
    chosen = decisions(gen.CFG, ids, c1 + extension, [])
    manifest = pool_manifest(ids, c1 + extension, [])
    write(base / "final-decisions.json", chosen)
    write(base / "final-pool-manifest.json", manifest)
    inputs = {i["task_id"]: i for i in read(gen.session_dir(1, root) / "inputs.json") if i["arm"] == "iid"}
    entry_points = {t: inputs[t]["entry_point"] for t in ids}
    scored = {t: {h for h, s in v.items() if s != "unknown"} for t, v in c1_states(root).items()}
    batches = enrollment(ids, entry_points, chosen, manifest, scored)
    hidden = []
    for index in range(BATCHES):
        hidden.extend(c1score.load_batch(root / C1 / "score-inputs", index)[1])
    if [r["task_id"] for r in hidden] != ids:
        raise ValueError("c1_hidden_order")
    enroll = {"scope": "reasoning8192 answers, pool8192 selections and unscored pool programs",
              "sessions": sessions, "final_decisions_sha256": sha(base / "final-decisions.json"),
              "final_pool_manifest_sha256": sha(base / "final-pool-manifest.json"), "batches": batches}
    target.mkdir(parents=True)
    write(target / "enrollment.json", enroll)
    pack = {"enrollment_sha256": digest(enroll), "payload_sha256": {}, "logical_task_count": 48,
            "final_rows_returned": 0, "hidden_source": C1 + "/score-inputs",
            "hidden_source_manifest_sha256": sha(root / C1 / "score-inputs" / "manifest.json")}
    for batch in batches:
        index = batch["batch_index"]
        payload = {"schema_version": 1, "enrollment_sha256": digest(enroll), "batch": batch,
                   "hidden_rows": hidden[index * TASKS_PER_BATCH:(index + 1) * TASKS_PER_BATCH]}
        write(target / ("batch-%d.json" % index), payload)
        pack["payload_sha256"][str(index)] = {"canonical": digest(payload), "file": sha(target / ("batch-%d.json" % index))}
    write(target / "manifest.json", pack)
    write(base / "scoring-dispatch-intent.json", {"workflow": WORKFLOW, "max_dispatches": 1,
                                                  "batches": list(range(BATCHES)), "automatic_retries": 0})
    return pack


def run(inputs, batch_index, output):
    from bigcode_synthetic_preflight import require_container
    isolation = require_container()
    batch, hidden = c1score.load_batch(inputs, batch_index)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    c1score.durable(output / "runtime.json", {"batch_index": batch_index, "isolation": isolation, "max_attempts": 1,
                                              "driver_seconds": DRIVER_SECONDS, "max_program_runs": MAX_PROGRAM_RUNS})
    for name in ("pip-freeze.txt", "pin-audit.json"):
        (output / name).write_bytes((Path("/app") / name).read_bytes())
    signal.alarm(DRIVER_SECONDS)
    _, summary = c1score.score_batch(batch, hidden, output / "scores")
    signal.alarm(0)
    return summary


def _state(selected, states, reference_valid):
    if not reference_valid:
        return "unknown"
    if selected["status"] in ("generation_incomplete", "lost_call"):
        return "unknown"
    if selected["status"] == "no_eligible_candidate":
        return "failure"
    return states.get(selected["code_sha256"], "unknown")


def analyze(root=ROOT, artifacts=None, report=None):
    import bigcode_selected_scorer as base_scorer
    from verifier_study.iid_evidence import aggregate
    root = Path(root)
    base = root / BASE
    enroll = read(base / "score-inputs" / "enrollment.json")
    pack = read(base / "score-inputs" / "manifest.json")
    if digest(enroll) != pack["enrollment_sha256"] or sha(base / "final-decisions.json") != enroll["final_decisions_sha256"]:
        raise ValueError("frozen_enrollment_changed")
    old = c1_states(root)
    c1 = {r["task_id"]: r["outcomes"] for r in read(root / C1 / "development-analysis.json")["aggregate"]["task_results"]}
    anchors = {a["task_id"]: a["arms"] for a in read(root / OCT15 / "development-task-matrix.json")}
    received, missing = {}, []
    for index in range(BATCHES):
        path = Path(artifacts) / ("cap8192-%d" % index) / "scores" / "task-results.jsonl"
        if not path.exists():
            missing.append(index)
            continue
        expected = {t["task_id"]: t for t in enroll["batches"][index]["tasks"]}
        for raw in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(raw)
            task = expected.get(row["task_id"])
            if task is None or row["task_id"] in received:
                raise ValueError("foreign_or_duplicate_task")
            if set(row["candidate_states"]) != {c["code_sha256"] for c in task["candidates"]}:
                raise ValueError("candidate_set_changed")
            received[row["task_id"]] = row
    manifest = read(base / "final-pool-manifest.json")
    rows, diagnostics = [], {"missing_batches": missing, "reused_c1_states": 0}
    for batch in enroll["batches"]:
        for task in batch["tasks"]:
            tid = task["task_id"]
            got = received.get(tid)
            valid = got is not None and base_scorer.valid_pass(got["reference"]) and tid != INVALID_REFERENCE
            states = got["candidate_states"] if got else {}
            outcomes = {arm: anchors[tid][arm]["outcome"] for arm in ("original", "no_trace", "reserved")}
            outcomes["s2_4096"] = c1[tid]["s2_ast_cluster"]
            outcomes["pool_oracle_4096"] = c1[tid]["pool_oracle"]
            outcomes[REASONING] = _state(task["reasoning"], states, valid)
            for name in SELECTORS:
                outcomes[name] = _state(task["selected"][name], states, valid)
            # New known states win; a program this run did not reach keeps its known c1 state.
            pool_states = dict(old.get(tid, {}))
            pool_states.update({h: v for h, v in states.items() if v != "unknown" or h not in pool_states})
            if not valid:
                pool_states = {}
            diagnostics["reused_c1_states"] += sum(1 for h, v in old.get(tid, {}).items()
                                                   if valid and v != "unknown" and states.get(h, "unknown") == "unknown")
            values = [pool_states.get(item["code_sha256"], "unknown")
                      for item in manifest if item["task_id"] == tid]
            if not valid:
                outcomes["pool_oracle"] = "unknown"
            elif "success" in values:
                outcomes["pool_oracle"] = "success"
            elif task["pool_complete"] and not task["pool_lost_calls"] and all(v == "failure" for v in values):
                outcomes["pool_oracle"] = "failure"
            else:
                outcomes["pool_oracle"] = "unknown"
            rows.append({"task_id": tid, "outcomes": outcomes})
    ids = [r["task_id"] for r in rows]
    result = aggregate(ids, rows, arms=ARMS, contrasts=CONTRASTS)
    decision, exact_p = decide(result["contrasts"]["_minus_".join(CONTRASTS[0][:2])])
    diagnostics.update(generation_diagnostics(root))
    analysis = {"enrollment_sha256": pack["enrollment_sha256"], "aggregate": result, "decision": decision,
                "primary_exact_mcnemar_p": exact_p,
                "diagnostics": diagnostics,
                "limitations": ["Adaptive exposed development48; anchors and the 4096 pool are cached from earlier runs.",
                                "Equal output-token ceiling, not equal compute.",
                                "Pool oracle is a coverage diagnostic, not a selected accuracy."]}
    write(base / "development-analysis.json", analysis)
    if report:
        write_report(Path(report), analysis)
    return analysis


def mcnemar_p(wins, losses):
    """Exact two-sided McNemar (binomial) p-value on the known discordant pairs."""
    n, k = wins + losses, min(wins, losses)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def decide(primary):
    """The card's frozen rule: a direction needs bounds that exclude 0 and exact McNemar p < 0.05.

    On 48 tasks the bounds alone pick a direction about 60% of the time when there is no true
    difference (net two known wins), so they route nothing by themselves.
    """
    low, high = primary["paired_difference_bounds"]
    p = mcnemar_p(primary["known_wins"], primary["known_losses"])
    if low > 0 and p < 0.05:
        return "reasoning_ahead", p
    if high < 0 and p < 0.05:
        return "pool_ahead", p
    return "no_detectable_difference", p


def generation_diagnostics(root=ROOT):
    """Thinking closure and cap use at 8192, and whether each trace repeats its October15 4096 prefix."""
    ids, _, extension, _ = final_state(root)
    think = {r["task_id"]: r for r in extension if r["arm"] == "reasoning" and not r.get("lost")}
    old = {r["task_id"]: r for r in read(Path(root) / OCT15 / "cached-generations.json")
           if r["arm"] == "reasoning" and r["call_index"] == 0}
    for raw in (Path(root) / OCT15 / "recovery-01" / "generations.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(raw)
        if r["stage"] == "original":
            old[r["task_id"]] = r
    same_prefix = sum(1 for t, r in think.items() if t in old
                      and r["output_ids"][:len(old[t]["output_ids"])] == old[t]["output_ids"][:len(r["output_ids"])])
    pool = [r for r in extension if r["arm"] == "iid" and not r.get("lost")]
    per_arm = {}
    for name, found in (("reasoning8192", list(think.values())), ("pool_new_calls", pool)):
        per_arm[name] = {"calls": len(found), "output_tokens": sum(r["output_tokens"] for r in found),
                         "wall_seconds": sum(r["wall_seconds"] for r in found),
                         "max_peak_vram_bytes": max((r["peak_vram_bytes"] for r in found), default=None)}
    return {"per_arm": per_arm,"reasoning_calls": len(think), "thinking_closed": sum("</think>" in r["raw_output"] for r in think.values()),
            "reasoning_cap_hits": sum(r["cap_hit"] for r in think.values()),
            "reasoning_output_tokens": sum(r["output_tokens"] for r in think.values()),
            "reasoning_repeats_october15_prefix": same_prefix, "pool_new_calls": len(pool),
            "pool_new_output_tokens": sum(r["output_tokens"] for r in pool),
            "soft_time_limit_hits": sum(1 for r in extension if r.get("soft_time_limit_reached")),
            "max_peak_vram_bytes": max((r["peak_vram_bytes"] for r in extension if not r.get("lost")), default=None),
            "resource_limited_calls": sum(1 for r in extension if r.get("resource_limited")),
            "lost_calls": sum(1 for r in extension if r.get("lost"))}


def write_report(path, analysis):
    acc = analysis["aggregate"]["accuracy"]
    lines = ["# Thinking versus the iid pool at an 8192 output-token ceiling", "",
             "BigCodeBench-Hard development48, Qwen3-4B. `reasoning8192` repeats the October15 `original` thinking call "
             "with the cap raised from 4096 to 8192; the pool extends the sealed c1 pool from 4096 to 8192 output tokens "
             "with the same selectors. Adaptive exposed development evidence.", "",
             "| Arm | Success | Failure | Unknown |", "| --- | ---: | ---: | ---: |"]
    for arm in ARMS:
        lines.append("| %s | %d | %d | %d |" % (arm, acc[arm]["success"], acc[arm]["failure"], acc[arm]["unknown"]))
    for name, c in analysis["aggregate"]["contrasts"].items():
        lo, hi = c["paired_difference_bounds"]
        lines += ["", "## %s (%s)" % (name, c["role"]), "",
                  "%d known wins, %d known losses among %d known pairs. Full48 identification bounds: %.2f to %.2f percentage points."
                  % (c["known_wins"], c["known_losses"], c["known_pairs"], lo * 100, hi * 100)]
    lines += ["", "## Diagnostics", "", "```json", json.dumps(analysis["diagnostics"], indent=2), "```", "",
              "Decision under the card's frozen rule: **%s**." % analysis["decision"], ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["export", "run", "analyze"])
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--batch", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.mode == "export":
        print(json.dumps({"payloads": len(export()["payload_sha256"])}))
    elif args.mode == "run":
        print(json.dumps(run(args.inputs, args.batch, args.output)), flush=True)
    else:
        result = analyze(artifacts=args.artifacts, report=args.report)
        print(json.dumps({"decision": result["decision"], "diagnostics": result["diagnostics"]}))


if __name__ == "__main__":
    main()
