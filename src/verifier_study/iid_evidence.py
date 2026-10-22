"""Execution-evidence selectors on the fixed c1 iid pool.

JSON and text only. No dataset download, model, hidden rows or program
execution here: probes run inside the restricted scorer container, and
outcomes are joined afterwards from the saved c1 scoring artifacts.
"""
import ast
import doctest
import hashlib
import json
import random
import warnings

from verifier_study.iid_pool import normalized_ast

PROBE_MARK = "IID_EVIDENCE_PROBE_V1 "
SELECTORS = ("e1_examples_then_behaviour", "e2_behaviour_only")
STATUSES = ("match", "mismatch", "ran", "exception", "timeout", "not_reached")
BATCHES, TASKS_PER_BATCH = 8, 6
DRIVER_SECONDS, MAX_PROGRAM_RUNS = 2400, 90
MAX_EXAMPLES = 32
INVALID_REFERENCE = "BigCodeBench/657"
STATES = ("success", "failure", "unknown")
ANCHORS = ("original", "no_trace", "reserved")
ARMS = ANCHORS + ("s2_ast_cluster",) + SELECTORS + ("pool_oracle",)
# Rows minus columns; the first is the card's primary estimand.
CONTRASTS = (("e1_examples_then_behaviour", "s2_ast_cluster", "primary"),
             ("e2_behaviour_only", "s2_ast_cluster", "secondary"),
             ("e1_examples_then_behaviour", "original", "secondary"),
             ("e1_examples_then_behaviour", "no_trace", "secondary"),
             ("e1_examples_then_behaviour", "reserved", "exploratory"))


def code_sha(code):
    return hashlib.sha256(code.encode()).hexdigest()


def examples(complete_prompt):
    """Public docstring examples as (source, want, exc_msg), in doctest order; nothing is run."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(complete_prompt)
    parser = doctest.DocTestParser()
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc is not None:
                found.extend((e.source, e.want, e.exc_msg) for e in parser.get_examples(doc))
    return found[:MAX_EXAMPLES]


PROBE_TEMPLATE = '''

import json as _probe_json
import unittest as _probe_unittest

_PROBE_MARK = {mark!r}
_PROBE_EXAMPLES = {examples!r}


def _probe_digest(text):
    import hashlib
    import re
    text = " ".join(re.sub(r"0x[0-9a-fA-F]+", "0x?", text).split())
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _probe_run_examples(namespace, examples):
    import doctest
    import io
    import sys
    import traceback
    checker = doctest.OutputChecker()
    flags = doctest.NORMALIZE_WHITESPACE | doctest.ELLIPSIS
    records = []
    stopped = False
    for source, want, exc_msg in examples:
        if stopped:
            records.append({{"status": "not_reached"}})
            continue
        buffer, saved, error = io.StringIO(), sys.stdout, None
        sys.stdout = buffer
        try:
            exec(compile(source, "<public-example>", "single"), namespace)
        except BaseException as exc:  # recorded, never re-raised
            error = exc
        finally:
            sys.stdout = saved
        got = buffer.getvalue()
        if error is not None and type(error).__name__ == "TimeoutException":
            records.append({{"status": "timeout"}})
            stopped = True
        elif error is not None:
            message = traceback.format_exception_only(type(error), error)[-1]
            if exc_msg is not None:
                status = "match" if checker.check_output(exc_msg, message, flags) else "mismatch"
            else:
                status = "exception"
            records.append({{"status": status, "exception": type(error).__name__, "output_sha256": _probe_digest(got)}})
        elif exc_msg is not None:
            records.append({{"status": "mismatch", "output_sha256": _probe_digest(got)}})
        elif want.strip():
            status = "match" if checker.check_output(want, got, flags) else "mismatch"
            records.append({{"status": status, "output_sha256": _probe_digest(got)}})
        else:
            records.append({{"status": "ran", "output_sha256": _probe_digest(got)}})
    return records


class TestCases(_probe_unittest.TestCase):
    def test_probe(self):
        records = _probe_run_examples(dict(globals()), _probe_json.loads(_PROBE_EXAMPLES))
        raise AssertionError(_PROBE_MARK + _probe_json.dumps(records, sort_keys=True))
'''


def probe_test_code(task_examples):
    """unittest source that runs the public examples once and reports through its assertion message."""
    payload = json.dumps([list(e) for e in task_examples], sort_keys=True)
    return PROBE_TEMPLATE.format(mark=PROBE_MARK, examples=payload)


def parse_probe(result, count):
    """Per-example records from one program result, or None if the probe did not report."""
    if not isinstance(result, dict) or result.get("program_index") is None:
        return None
    details = result.get("raw_details")
    trace = details.get("test_probe") if isinstance(details, dict) else None
    if not isinstance(trace, str) or PROBE_MARK not in trace:
        return None
    text = trace.split(PROBE_MARK, 1)[1].split("\n", 1)[0]
    try:
        records = json.loads(text)
    except ValueError:
        return None
    if not isinstance(records, list) or len(records) != count:
        return None
    for r in records:
        if not isinstance(r, dict) or r.get("status") not in STATUSES:
            return None
    return records


def signature(records):
    """Behaviour key: status, exception type and normalized output hash per example."""
    return json.dumps([[r["status"], r.get("exception"), r.get("output_sha256")] for r in records])


def s2_pick(calls):
    """The sealed S2 rule on (call_index, code) pairs: largest normalized-AST cluster, ties to lowest first call."""
    clusters = {}
    for call_index, code in sorted(calls):
        key = normalized_ast(code) or ("unparsable", call_index)
        clusters.setdefault(key, []).append((call_index, code))
    best = min(clusters.values(), key=lambda group: (-len(group), group[0][0]))
    return best[0]


def choose(calls, probes, use_wants):
    """E1 (use_wants) or E2 on one task.

    calls: (call_index, code) for every eligible call; duplicates count per call.
    probes: code_sha256 -> per-example records, or None when the probe did not report.
    """
    keep = list(calls)
    if use_wants:
        def matches(code):
            records = probes.get(code_sha(code))
            return -1 if records is None else sum(r["status"] == "match" for r in records)
        top = max(matches(code) for _, code in keep)
        keep = [c for c in keep if matches(c[1]) == top]
    else:
        keep = [c for c in keep if probes.get(code_sha(c[1])) is not None] or keep
    groups = {}
    for call_index, code in keep:
        records = probes.get(code_sha(code))
        key = "missing" if records is None else signature(records)
        groups.setdefault(key, []).append((call_index, code))
    largest = max(len(g) for g in groups.values())
    union = [c for g in groups.values() if len(g) == largest for c in g]
    call_index, code = s2_pick(union)
    return {"selected_call_index": call_index, "code_sha256": code_sha(code),
            "candidates_after_wants": len(keep), "behaviour_groups": len(groups), "largest_group": largest,
            "tied_groups": sum(len(g) == largest for g in groups.values())}


def probe_batches(task_ids, entry_points, task_examples, manifest):
    """Eight batches of six tasks; one probe per unique eligible program, in first-call order."""
    if len(task_ids) != 48 or len(set(task_ids)) != 48:
        raise ValueError("fixed48_required")
    pools = {t: {} for t in task_ids}
    for item in sorted(manifest, key=lambda i: (i["task_id"], i["call_index"])):
        if item["task_id"] not in pools or item["code_sha256"] != code_sha(item["code"]):
            raise ValueError("pool_manifest_binding")
        pools[item["task_id"]].setdefault(item["code_sha256"], item["code"])
    result = []
    for index in range(BATCHES):
        tasks = []
        for tid in task_ids[index * TASKS_PER_BATCH:(index + 1) * TASKS_PER_BATCH]:
            tasks.append({"task_id": tid, "entry_point": entry_points[tid],
                          "examples": [list(e) for e in task_examples[tid]],
                          "candidates": [{"code_sha256": h, "code": c} for h, c in pools[tid].items()]})
        result.append({"batch_index": index, "tasks": tasks, "driver_seconds": DRIVER_SECONDS,
                       "max_program_runs": MAX_PROGRAM_RUNS, "max_attempts": 1})
    return result


def outcome(task_id, selected_sha, states, reference_valid):
    if task_id == INVALID_REFERENCE or not reference_valid:
        return "unknown"
    return states.get(selected_sha, "unknown")


def _percentile(values, q):
    values = sorted(values)
    p = (len(values) - 1) * q
    j = int(p)
    return values[j] + (values[min(j + 1, len(values) - 1)] - values[j]) * (p - j)


def aggregate(task_ids, rows, arms=ARMS, contrasts=CONTRASTS, replicates=10000, seed=20261018):
    """The c1 analysis (iid_pool_scoring.aggregate) with this card's arms and contrasts."""
    if len(task_ids) != 48 or len(set(task_ids)) != 48:
        raise ValueError("full48_required")
    if replicates != 10000 or seed != 20261018:
        raise ValueError("frozen_bootstrap_required")
    byid = {}
    for row in rows:
        if row["task_id"] not in task_ids or row["task_id"] in byid:
            raise ValueError("duplicate_or_foreign_score")
        if set(row["outcomes"]) != set(arms) or any(v not in STATES for v in row["outcomes"].values()):
            raise ValueError("invalid_outcomes")
        byid[row["task_id"]] = row["outcomes"]
    full = [byid.get(t, dict.fromkeys(arms, "unknown")) for t in task_ids]
    accuracy = {}
    for arm in arms:
        counts = {s: sum(r[arm] == s for r in full) for s in STATES}
        accuracy[arm] = dict(counts, bounds=[counts["success"] / 48, (counts["success"] + counts["unknown"]) / 48])
    if "pool_oracle" in accuracy:
        accuracy["pool_oracle"]["role"] = "diagnostic only; not a selected accuracy"
    intervals = {"success": (1, 1), "failure": (0, 0), "unknown": (0, 1)}
    rng = random.Random(seed)
    draws = [rng.choices(range(48), k=48) for _ in range(replicates)]  # shared by every contrast
    result = {}
    for treated, control, role in contrasts:
        lower, upper = [], []
        matrix = {a: {b: 0 for b in STATES} for a in STATES}
        for row in full:
            a, b = intervals[row[treated]], intervals[row[control]]
            lower.append(a[0] - b[1])
            upper.append(a[1] - b[0])
            matrix[row[treated]][row[control]] += 1
        known = all(l == u for l, u in zip(lower, upper))
        lows = [sum(lower[k] for k in d) / 48 for d in draws]
        ups = [sum(upper[k] for k in d) / 48 for d in draws]
        result[treated + "_minus_" + control] = {
            "role": role, "matrix_rows": treated, "matrix_columns": control, "matrix": matrix,
            "known_wins": matrix["success"]["failure"], "known_losses": matrix["failure"]["success"],
            "known_pairs": sum(matrix[a][b] for a in STATES[:2] for b in STATES[:2]),
            "paired_difference_bounds": [sum(lower) / 48, sum(upper) / 48],
            "paired_point_estimate": sum(lower) / 48 if known else None,
            "bootstrap": {"seed": seed, "replicates": replicates,
                          "lower_endpoint_95": [_percentile(lows, .025), _percentile(lows, .975)],
                          "upper_endpoint_95": [_percentile(ups, .025), _percentile(ups, .975)],
                          "interpretation": "paired percentile interval" if known else
                          "descriptive endpoint sensitivity; no missing-at-random estimate or confidence-set coverage claim"}}
    return {"denominator": 48, "received_rows": len(rows), "accuracy": accuracy, "contrasts": result,
            "task_results": [{"task_id": t, "outcomes": o} for t, o in zip(task_ids, full)],
            "scope": "adaptive exposed development; fixed c1 pool; anchors cached from October15"}


def decision(primary):
    """The card's frozen reading of the primary contrast's identification bounds."""
    low, high = primary["paired_difference_bounds"]
    if low > 0:
        return "positive"
    if high < 0:
        return "negative"
    return "null"
