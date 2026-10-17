"""Three-arm context-content comparison with a reused scored anchor.

JSON-only analysis. No dataset loading, generated program execution or tokenizer.
"""
import hashlib
import random

ARMS = ("saved_prefix", "filler", "empty")
STATES = ("success", "failure", "unknown")


def arm_order(tid):
    return sorted(ARMS, key=lambda arm: hashlib.sha256(
        (tid + "|" + arm + "|20261017").encode()).hexdigest())


def batches(verified):
    ids = verified["plan"]["task_ids"]
    if len(ids) != 48 or len(set(ids)) != 48:
        raise ValueError("fixed48_required")
    decisions = verified["decisions"]
    bykey = {(d["task_id"], d["arm"]): d for d in decisions}
    if len(decisions) != 144 or set(bykey) != {(t, a) for t in ids for a in ARMS}:
        raise ValueError("three_arm_decision_keys")
    result = []
    for index in range(4):
        tasks = []
        for tid in ids[index * 12:(index + 1) * 12]:
            order = [a for a in arm_order(tid) if a != "saved_prefix"]
            entry = verified["inputs"][(tid, "filler")]["entry_point"]
            if verified["inputs"][(tid, "empty")]["entry_point"] != entry:
                raise ValueError("entry_point_changed_between_arms")
            choices = [bykey[(tid, arm)] for arm in order]
            for choice in choices:
                if type(choice["generation_complete"]) is not bool:
                    raise ValueError("invalid_completion_flag")
                if choice["code"] is not None and not isinstance(choice["code"], str):
                    raise ValueError("invalid_selected_code")
                if choice["code"] is not None and not choice["generation_complete"]:
                    raise ValueError("selected_incomplete_generation")
            tasks.append({"task_id": tid, "entry_point": entry,
                          "arm_order": order, "decisions": choices,
                          "preserve_invalid_reference": tid == "BigCodeBench/657"})
        result.append({"batch_index": index, "tasks": tasks, "driver_seconds": 2400,
                       "max_program_runs": 36, "max_attempts": 1})
    return result


def aggregate(task_ids, rows, replicates=10000, seed=20261017):
    if len(task_ids) != 48 or len(set(task_ids)) != 48:
        raise ValueError("full48_required")
    if replicates != 10000 or seed != 20261017:
        raise ValueError("frozen_bootstrap_required")
    byid = {}
    for row in rows:
        tid = row["task_id"]
        if tid not in task_ids or tid in byid:
            raise ValueError("duplicate_or_foreign_score")
        if set(row["outcomes"]) != set(ARMS):
            raise ValueError("invalid_arms")
        if any(value not in STATES for value in row["outcomes"].values()):
            raise ValueError("invalid_outcome")
        byid[tid] = row["outcomes"]
    full = [byid.get(t, dict.fromkeys(ARMS, "unknown")) for t in task_ids]
    accuracy = {}
    for arm in ARMS:
        counts = {state: sum(r[arm] == state for r in full) for state in STATES}
        accuracy[arm] = dict(counts, bounds=[counts["success"] / 48,
            (counts["success"] + counts["unknown"]) / 48])
    intervals = {"success": (1, 1), "failure": (0, 0), "unknown": (0, 1)}

    def percentile(values, q):
        values = sorted(values)
        p = (len(values) - 1) * q
        j = int(p)
        return values[j] + (values[min(j + 1, len(values) - 1)] - values[j]) * (p - j)

    contrasts = {}
    # Same task-index bootstrap draws for both prespecified paired contrasts.
    rng = random.Random(seed)
    draws = [rng.choices(range(48), k=48) for _ in range(replicates)]
    for control in ("filler", "empty"):
        lower, upper = [], []
        matrix = {treated: {baseline: 0 for baseline in STATES} for treated in STATES}
        for row in full:
            a, b = intervals[row["saved_prefix"]], intervals[row[control]]
            lower.append(a[0] - b[1])
            upper.append(a[1] - b[0])
            matrix[row["saved_prefix"]][row[control]] += 1
        known = all(l == u for l, u in zip(lower, upper))
        lows = [sum(lower[k] for k in indexes) / 48 for indexes in draws]
        ups = [sum(upper[k] for k in indexes) / 48 for indexes in draws]
        contrasts["saved_prefix_minus_" + control] = {
            "role": "primary" if control == "filler" else "secondary",
            "matrix_rows": "saved_prefix", "matrix_columns": control, "matrix": matrix,
            "known_wins": matrix["success"]["failure"],
            "known_losses": matrix["failure"]["success"],
            "known_pairs": sum(matrix[a][b] for a in STATES[:2] for b in STATES[:2]),
            "paired_difference_bounds": [sum(lower) / 48, sum(upper) / 48],
            "paired_point_estimate": sum(lower) / 48 if known else None,
            "bootstrap": {"seed": seed, "replicates": replicates,
                "lower_endpoint_95": [percentile(lows, .025), percentile(lows, .975)],
                "upper_endpoint_95": [percentile(ups, .025), percentile(ups, .975)],
                "interpretation": "paired percentile interval" if known else
                "descriptive endpoint sensitivity; no missing-at-random estimate or confidence-set coverage claim"}}
    return {"denominator": 48, "received_rows": len(rows), "accuracy": accuracy,
            "contrasts": contrasts, "task_results": [dict(task_id=t, outcomes=o)
                for t, o in zip(task_ids, full)],
            "scope": "adaptive exposed development; saved_prefix is cached, filler prefill is not serial compute"}


def merge_anchor(task_ids, anchors, new_rows):
    """Reuse every old reserved outcome; only new controls use new scoring rows."""
    if [r["task_id"] for r in anchors] != task_ids:
        raise ValueError("anchor_task_order")
    byid = {}
    for row in new_rows:
        if row["task_id"] in byid or row["task_id"] not in task_ids:
            raise ValueError("duplicate_or_foreign_score")
        if set(row["outcomes"]) != {"filler", "empty"} or any(x not in STATES for x in row["outcomes"].values()):
            raise ValueError("invalid_new_outcomes")
        byid[row["task_id"]] = row
    out = []
    for anchor in anchors:
        tid = anchor["task_id"]
        state = anchor["arms"]["reserved"]["outcome"]
        if state not in STATES:
            raise ValueError("invalid_anchor_outcome")
        if tid in {"BigCodeBench/509", "BigCodeBench/1039", "BigCodeBench/657"} and state != "unknown":
            raise ValueError("old_unknown_changed")
        current = byid.get(tid, {"outcomes": {"filler": "unknown", "empty": "unknown"}})
        if tid == "BigCodeBench/657" and any(x != "unknown" for x in current["outcomes"].values()):
            raise ValueError("cached_invalid_reference_repaired")
        out.append({"task_id": tid, "outcomes": {"saved_prefix": state, **current["outcomes"]}})
    return out
