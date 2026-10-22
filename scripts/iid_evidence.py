"""Execution-evidence selectors on the fixed c1 iid pool (card: runs/bigcode-iid-evidence-20261022).

verify   check frozen bindings and that S2 recomputed from the pool equals the sealed S2
prepare  download the pinned public parquet, project the 48 development rows (public
         columns only), check hashes, extract docstring examples, write probe batches
run      inside the restricted scorer container: one probe per unique eligible program
select   E1/E2 decisions from probe artifacts only (no hidden outcome is read)
analyze  join decisions with saved c1 candidate states and October15 anchors; report

No model, generation or host execution of candidate code. Hidden tests are never read
except the saved c1 candidate states, and only after selector-decisions.json is written.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src").exists():
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
from verifier_study.iid_evidence import (ANCHORS, ARMS, BATCHES, CONTRASTS, DRIVER_SECONDS,  # noqa: E402
                                         INVALID_REFERENCE, MAX_PROGRAM_RUNS, SELECTORS, TASKS_PER_BATCH,
                                         aggregate, choose, code_sha, decision, examples, outcome,
                                         parse_probe, probe_batches, probe_test_code, s2_pick)

CONFIG = "configs/iid-evidence.json"
RUN = "runs/bigcode-iid-evidence-20261022"
C1 = "runs/bigcode-iid-pool-20261018-c1"
PUBLIC = "runs/bigcode-public-enrollment-20261007"
PARENT = "runs/bigcode-answer-budget-20261015"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def durable(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def verify(root=ROOT):
    """Frozen bindings, then S2 recomputed from the pool manifest must equal the sealed S2 for all 48."""
    root = Path(root)
    cfg = read(root / CONFIG)
    bad = sorted(p for p, h in cfg["bindings"].items() if not (root / p).exists() or sha(root / p) != h)
    if bad:
        raise ValueError("binding_mismatch:" + ",".join(bad))
    task_ids = read(root / C1 / "plan.json")["task_ids"]
    manifest = read(root / C1 / "pool-manifest.json")
    sealed = {d["task_id"]: d for d in read(root / C1 / "selected-decisions.json") if d["selector"] == "s2_ast_cluster"}
    if len(task_ids) != 48 or set(sealed) != set(task_ids):
        raise ValueError("c1_task_set")
    calls = {t: [] for t in task_ids}
    for item in manifest:
        calls[item["task_id"]].append((item["call_index"], item["code"]))
    for tid in task_ids:
        s = sealed[tid]
        if s["status"] != "selected" or not calls[tid]:
            raise ValueError("s2_not_selected:" + tid)
        call_index, code = s2_pick(calls[tid])
        if call_index != s["selected_call_index"] or code != s["code"]:
            raise ValueError("s2_recompute_mismatch:" + tid)
    return {"task_ids": task_ids, "calls": calls, "sealed_s2": {t: code_sha(sealed[t]["code"]) for t in task_ids},
            "manifest": manifest, "config": cfg}


def project_public(root, parquet):
    """The parent's column-restricted projection of the 48 development rows, checked byte for byte."""
    from bigcode_public import project_parquet
    root = Path(root)
    enrollment = read(root / PUBLIC / "enrollment.json")
    rows = project_parquet(parquet, enrollment["development_ids"])
    rows.sort(key=lambda row: row["task_id"])
    encoded = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")
    if hashlib.sha256(encoded).hexdigest() != read(root / PUBLIC / "manifest.json")["development_projection_sha256"]:
        raise ValueError("development_projection_mismatch")
    review = {t["task_id"]: t["complete_prompt_sha256"] for t in read(root / PUBLIC / "public-portability-review.json")["per_task"]}
    for r in rows:
        if hashlib.sha256(r["complete_prompt"].encode("utf-8")).hexdigest() != review.get(r["task_id"]):
            raise ValueError("complete_prompt_mismatch:" + r["task_id"])
    return {r["task_id"]: r for r in rows}


def prepare(root=ROOT, out=None, parquet=None):
    root = Path(root)
    checked = verify(root)
    cfg = checked["config"]["source"]
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError("prepare_output_not_empty")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="iid-evidence-public-") as directory:
        if parquet is None:
            request = urllib.request.Request(cfg["url"], headers={"User-Agent": "codegen-verifier-study-public-projection"})
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read(cfg["source_bytes"] + 1)
            if len(body) != cfg["source_bytes"] or hashlib.sha256(body).hexdigest() != cfg["source_sha256"]:
                raise ValueError("pinned_parquet_mismatch")
            parquet = Path(directory) / "source.parquet"
            parquet.write_bytes(body)
            del body
        elif sha(parquet) != cfg["source_sha256"]:
            raise ValueError("pinned_parquet_mismatch")
        public = project_public(root, parquet)
    task_ids = checked["task_ids"]
    task_examples = {t: examples(public[t]["complete_prompt"]) for t in task_ids}
    entry_points = {t: public[t]["entry_point"] for t in task_ids}
    batches = probe_batches(task_ids, entry_points, task_examples, checked["manifest"])
    files = {}
    for batch in batches:
        path = out / ("batch-%d.json" % batch["batch_index"])
        durable(path, batch)
        files[str(batch["batch_index"])] = sha(path)
    summary = {"task_ids": task_ids, "batch_sha256": files,
               "examples": {t: len(task_examples[t]) for t in task_ids},
               "want_bearing_examples": {t: sum(bool(e[1].strip()) or e[2] is not None for e in task_examples[t]) for t in task_ids},
               "unique_programs": sum(len(t["candidates"]) for b in batches for t in b["tasks"]),
               "public_columns_only": True, "final_rows_projected": False, "hidden_rows_read": False}
    durable(out / "inputs-manifest.json", summary)
    return summary


def run_batch(batch, output, evaluate=None, clock=time.monotonic):
    """Inside the restricted container: probe every unique eligible program within the fixed budget."""
    import bigcode_selected_scorer as base
    base.require_container()
    if evaluate is None:
        from bigcode_scoring_runtime import run_program as evaluate
    if (len(batch["tasks"]) != TASKS_PER_BATCH or batch["driver_seconds"] != DRIVER_SECONDS
            or batch["max_program_runs"] != MAX_PROGRAM_RUNS or batch["max_attempts"] != 1):
        raise ValueError("fixed_batch_limits_required")
    for task in batch["tasks"]:
        for c in task["candidates"]:
            if c["code_sha256"] != code_sha(c["code"]):
                raise ValueError("candidate_code_binding")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    durable(output / "started.json", {"batch_index": batch["batch_index"], "max_attempts": 1})
    started, count = clock(), 0
    for task in batch["tasks"]:
        test_code = probe_test_code(task["examples"])
        for c in task["candidates"]:
            record = {"task_id": task["task_id"], "code_sha256": c["code_sha256"],
                      "test_code_sha256": code_sha(test_code)}
            if not base.program_fits(clock() - started, DRIVER_SECONDS, count, MAX_PROGRAM_RUNS):
                result = dict(record, raw_status="not_run", reason="full_program_budget_unavailable")
            else:
                count += 1
                record["program_index"] = count
                durable(output / "active-program.json", record)
                tick = clock()
                try:
                    result = evaluate(c["code"], test_code, task["entry_point"])
                except Exception as exc:
                    result = {"raw_status": "wrapper_exception", "error_type": type(exc).__name__}
                result = dict(result, **record, driver_program_seconds=clock() - tick)
                durable(output / ("program-%03d.json" % count), result)
                (output / "active-program.json").unlink()
            line = dict(record, raw_status=result.get("raw_status"),
                        records=parse_probe(result, len(task["examples"])))
            with (output / "probes.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(line) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
    summary = {"batch_index": batch["batch_index"], "program_runs": count,
               "driver_seconds": clock() - started, "max_attempts": 1}
    durable(output / "summary.json", summary)
    return summary


def load_probes(root, inputs, artifacts):
    """Probe records per (task, program) from the eight artifact folders, bound to the prepared batches."""
    inputs, artifacts = Path(inputs), Path(artifacts)
    manifest = read(inputs / "inputs-manifest.json")
    probes, missing_batches = {}, []
    for index in range(BATCHES):
        batch_path = inputs / ("batch-%d.json" % index)
        if sha(batch_path) != manifest["batch_sha256"][str(index)]:
            raise ValueError("batch_payload_binding:%d" % index)
        batch = read(batch_path)
        expected = {(t["task_id"], c["code_sha256"]): t for t in batch["tasks"] for c in t["candidates"]}
        folder = artifacts / ("evidence-%d" % index)
        lines = folder / "probes.jsonl"
        if not lines.exists():
            missing_batches.append(index)
            continue
        for raw in lines.read_text(encoding="utf-8").splitlines():
            row = json.loads(raw)
            key = (row["task_id"], row["code_sha256"])
            if key not in expected or key in probes:
                raise ValueError("foreign_or_duplicate_probe")
            task = expected[key]
            if row["test_code_sha256"] != code_sha(probe_test_code(task["examples"])):
                raise ValueError("probe_test_code_binding")
            if row.get("program_index") is not None:
                program = read(folder / ("program-%03d.json" % row["program_index"]))
                if program["code_sha256"] != row["code_sha256"] or parse_probe(program, len(task["examples"])) != row["records"]:
                    raise ValueError("probe_program_binding")
            probes[key] = row["records"]
    return probes, missing_batches, manifest


def select(root=ROOT, inputs=None, artifacts=None, out=None):
    root = Path(root)
    checked = verify(root)
    out = Path(out or root / RUN)
    target = out / "selector-decisions.json"
    if target.exists():
        raise ValueError("selector_decisions_exist_no_overwrite")
    probes, missing_batches, manifest = load_probes(root, inputs, artifacts)
    rows = []
    for tid in checked["task_ids"]:
        calls = checked["calls"][tid]
        mine = {code_sha(code): probes.get((tid, code_sha(code))) for _, code in calls}
        row = {"task_id": tid, "s2_ast_cluster": {"code_sha256": checked["sealed_s2"][tid]},
               "probed_programs": sum(v is not None for v in mine.values()), "unique_programs": len(mine)}
        for name, use_wants in zip(SELECTORS, (True, False)):
            row[name] = choose(calls, mine, use_wants)
        signatures = {json.dumps(v) for v in mine.values() if v is not None}
        row["distinct_behaviours"] = len(signatures)
        row["any_match"] = any(r["status"] == "match" for v in mine.values() if v for r in v)
        rows.append(row)
    durable(target, {"run_id": read(root / CONFIG)["run_id"], "inputs_manifest_sha256": sha(Path(inputs) / "inputs-manifest.json"),
                     "missing_batches": missing_batches, "hidden_outcomes_read": False, "decisions": rows})
    return target


def candidate_states(root):
    """Saved c1 per-program states and reference validity; read only after selection is written."""
    import bigcode_selected_scorer as base
    states, reference_valid = {}, {}
    paths = sorted((Path(root) / C1 / "scoring-artifacts").glob("batch*/scores/task-results.jsonl"))
    if len(paths) != BATCHES:
        raise ValueError("c1_scoring_batches")
    for path in paths:
        for raw in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(raw)
            states[row["task_id"]] = row["candidate_states"]
            reference_valid[row["task_id"]] = base.valid_pass(row["reference"])
    return states, reference_valid


def analyze(root=ROOT, out=None, report=None):
    root = Path(root)
    verify(root)
    out = Path(out or root / RUN)
    decisions_path = out / "selector-decisions.json"
    decisions = read(decisions_path)
    states, reference_valid = candidate_states(root)
    c1 = {r["task_id"]: r["outcomes"] for r in read(root / C1 / "development-analysis.json")["aggregate"]["task_results"]}
    anchors = {a["task_id"]: a["arms"] for a in read(root / PARENT / "development-task-matrix.json")}
    rows = []
    for d in decisions["decisions"]:
        tid = d["task_id"]
        valid = reference_valid.get(tid, False)
        outcomes = {arm: anchors[tid][arm]["outcome"] for arm in ANCHORS}
        outcomes["s2_ast_cluster"] = outcome(tid, d["s2_ast_cluster"]["code_sha256"], states.get(tid, {}), valid)
        if outcomes["s2_ast_cluster"] != c1[tid]["s2_ast_cluster"]:
            raise ValueError("s2_outcome_differs_from_c1:" + tid)
        for name in SELECTORS:
            outcomes[name] = outcome(tid, d[name]["code_sha256"], states.get(tid, {}), valid)
        outcomes["pool_oracle"] = c1[tid]["pool_oracle"]
        rows.append({"task_id": tid, "outcomes": outcomes})
    task_ids = [d["task_id"] for d in decisions["decisions"]]
    result = aggregate(task_ids, rows)
    primary = result["contrasts"]["_minus_".join(CONTRASTS[0][:2])]
    diagnostics = {
        "tasks_with_more_than_one_behaviour": sum(d["distinct_behaviours"] > 1 for d in decisions["decisions"]),
        "tasks_with_a_matched_expected_output": sum(d["any_match"] for d in decisions["decisions"]),
        "tasks_where_e1_differs_from_s2": sum(d[SELECTORS[0]]["code_sha256"] != d["s2_ast_cluster"]["code_sha256"]
                                              for d in decisions["decisions"]),
        "tasks_where_e2_differs_from_s2": sum(d[SELECTORS[1]]["code_sha256"] != d["s2_ast_cluster"]["code_sha256"]
                                              for d in decisions["decisions"]),
        "probed_programs": sum(d["probed_programs"] for d in decisions["decisions"]),
        "unique_programs": sum(d["unique_programs"] for d in decisions["decisions"]),
        "missing_batches": decisions["missing_batches"]}
    analysis = {"selector_decisions_sha256": sha(decisions_path), "aggregate": result, "diagnostics": diagnostics,
                "decision": decision(primary),
                "limitations": ["Adaptive exposed development48; per-candidate hidden outcomes existed before this run.",
                                "Public examples are partial oracles; a null result does not rule out execution evidence.",
                                "Anchors cached from October15; reserved is exploratory.",
                                "Pool oracle is a coverage diagnostic, not a selected accuracy."]}
    durable(out / "development-analysis.json", analysis)
    if report:
        write_report(Path(report), analysis)
    return analysis


def write_report(path, analysis):
    acc = analysis["aggregate"]["accuracy"]
    lines = ["# Execution-evidence selectors on the fixed c1 iid pool", "",
             "BigCodeBench-Hard development48, Qwen3-4B pool from `bigcode-iid-pool-20261018-c1` (no new generation). "
             "E1 keeps candidates matching the most public docstring examples, then votes by behaviour on those examples; "
             "E2 votes by behaviour only; both fall back to the sealed S2 rule. Adaptive exposed development evidence.", "",
             "| Arm | Success | Failure | Unknown |", "| --- | ---: | ---: | ---: |"]
    for arm in ARMS:
        lines.append("| %s | %d | %d | %d |" % (arm, acc[arm]["success"], acc[arm]["failure"], acc[arm]["unknown"]))
    for name, c in analysis["aggregate"]["contrasts"].items():
        lo, hi = c["paired_difference_bounds"]
        lines += ["", "## %s (%s)" % (name, c["role"]), "",
                  "%d known wins, %d known losses among %d known pairs. Full48 identification bounds: %.2f to %.2f percentage points."
                  % (c["known_wins"], c["known_losses"], c["known_pairs"], lo * 100, hi * 100)]
    d = analysis["diagnostics"]
    lines += ["", "## Diagnostics", "",
              "Probed %d of %d unique programs. Probes split the pool into more than one behaviour on %d tasks; "
              "at least one expected output matched on %d tasks. E1 differs from S2 on %d tasks, E2 on %d. Missing batches: %s."
              % (d["probed_programs"], d["unique_programs"], d["tasks_with_more_than_one_behaviour"],
                 d["tasks_with_a_matched_expected_output"], d["tasks_where_e1_differs_from_s2"],
                 d["tasks_where_e2_differs_from_s2"], d["missing_batches"] or "none"),
              "", "Decision under the card's frozen rule: **%s**." % analysis["decision"], ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("verify")
    p = sub.add_parser("prepare")
    p.add_argument("--out", required=True)
    p.add_argument("--parquet")
    r = sub.add_parser("run")
    r.add_argument("--inputs", required=True)
    r.add_argument("--output", required=True)
    r.add_argument("--batch", type=int, required=True)
    s = sub.add_parser("select")
    s.add_argument("--inputs", required=True)
    s.add_argument("--artifacts", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--report")
    args = parser.parse_args()
    if args.operation == "verify":
        checked = verify()
        print(json.dumps({"verified": True, "tasks": len(checked["task_ids"])}))
    elif args.operation == "prepare":
        print(json.dumps(prepare(out=args.out, parquet=args.parquet)["examples"]))
    elif args.operation == "run":
        batch = read(Path(args.inputs) / ("batch-%d.json" % args.batch))
        print(json.dumps(run_batch(batch, args.output)))
    elif args.operation == "select":
        print(select(inputs=args.inputs, artifacts=args.artifacts))
    else:
        result = analyze(report=args.report)
        print(json.dumps({"decision": result["decision"], "diagnostics": result["diagnostics"]}))


if __name__ == "__main__":
    main()
