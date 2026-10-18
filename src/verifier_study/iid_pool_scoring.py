"""Complete-pool scoring plan and analysis for the budget-matched iid pool.

JSON-only. No dataset loading, generated program execution or tokenizer. The
scorer script runs programs in restricted Docker and feeds per-candidate
states back into `task_outcomes`; `aggregate` is the prespecified analysis.
"""
import hashlib
import random

SELECTORS = ("s1_first_eligible", "s2_ast_cluster", "s3_seeded_random")
ORACLE = "pool_oracle"
ANCHORS = ("original", "no_trace")
ARMS = ANCHORS + SELECTORS + (ORACLE,)
STATES = ("success", "failure", "unknown")
BATCHES, TASKS_PER_BATCH = 8, 6
DRIVER_SECONDS, MAX_PROGRAM_RUNS = 2400, 75
INVALID_REFERENCE = "BigCodeBench/657"  # parent reference failed; preserved, never rerun
# Rows minus columns; the first is the card's primary estimand.
CONTRASTS = (("original", "s2_ast_cluster", "primary"), ("original", "s1_first_eligible", "secondary"),
             ("original", "s3_seeded_random", "secondary"), ("no_trace", "s2_ast_cluster", "secondary"))


def code_sha(code):
    return hashlib.sha256(code.encode()).hexdigest()


def batches(task_ids, entry_points, decisions, manifest):
    """Eight batches of six tasks; every unique eligible candidate, selected ones first."""
    if len(task_ids) != 48 or len(set(task_ids)) != 48:
        raise ValueError("fixed48_required")
    bykey = {(d["task_id"], d["selector"]): d for d in decisions}
    if len(decisions) != 144 or set(bykey) != {(t, s) for t in task_ids for s in SELECTORS}:
        raise ValueError("three_selector_decision_keys")
    pools = {t: [] for t in task_ids}
    for item in manifest:
        if item["task_id"] not in pools or item["code_sha256"] != code_sha(item["code"]):
            raise ValueError("pool_manifest_binding")
        pools[item["task_id"]].append(item)
    result = []
    for index in range(BATCHES):
        tasks = []
        for tid in task_ids[index * TASKS_PER_BATCH:(index + 1) * TASKS_PER_BATCH]:
            unique = {}
            for item in sorted(pools[tid], key=lambda i: i["call_index"]):
                unique.setdefault(item["code_sha256"], {"code_sha256": item["code_sha256"], "code": item["code"],
                                                        "call_indexes": [], "selected_by": []})
                unique[item["code_sha256"]]["call_indexes"].append(item["call_index"])
            selected = {}
            complete = {bykey[tid, s]["pool_complete"] for s in SELECTORS}
            if len(complete) != 1:
                raise ValueError("pool_completion_differs_between_selectors")
            for name in SELECTORS:
                choice = bykey[tid, name]
                if (choice["status"] == "selected") != (choice["code"] is not None):
                    raise ValueError("selected_status_code_mismatch")
                digest = None if choice["code"] is None else code_sha(choice["code"])
                if digest is not None:
                    if digest not in unique:
                        raise ValueError("selected_code_not_in_pool")
                    unique[digest]["selected_by"].append(name)
                selected[name] = {"status": choice["status"], "code_sha256": digest}
            candidates = sorted(unique.values(), key=lambda c: (not c["selected_by"], c["call_indexes"][0]))
            tasks.append({"task_id": tid, "entry_point": entry_points[tid], "pool_complete": complete.pop(),
                          "selected": selected, "candidates": candidates,
                          "preserve_invalid_reference": tid == INVALID_REFERENCE})
        result.append({"batch_index": index, "tasks": tasks, "driver_seconds": DRIVER_SECONDS,
                       "max_program_runs": MAX_PROGRAM_RUNS, "max_attempts": 1})
    return result


def schedule(batch):
    """Program order: per task the reference and selected candidates, then all other candidates."""
    first, rest = [], []
    for task in batch["tasks"]:
        first.append((task["task_id"], "reference"))
        for c in task["candidates"]:
            (first if c["selected_by"] else rest).append((task["task_id"], c["code_sha256"]))
    return first + rest


def task_outcomes(task, reference_valid, states):
    """states: code_sha256 -> success/failure/unknown for candidates that were classified."""
    out = {}
    for name in SELECTORS:
        choice = task["selected"][name]
        if not reference_valid or choice["status"] == "generation_incomplete":
            out[name] = "unknown"
        elif choice["status"] == "no_eligible_candidate":
            out[name] = "failure"
        else:
            out[name] = states.get(choice["code_sha256"], "unknown")
    values = [states.get(c["code_sha256"], "unknown") for c in task["candidates"]]
    if not reference_valid:
        out[ORACLE] = "unknown"
    elif "success" in values:
        out[ORACLE] = "success"
    elif task["pool_complete"] and all(v == "failure" for v in values):
        out[ORACLE] = "failure"
    else:
        out[ORACLE] = "unknown"
    return out


def merge_anchor(task_ids, anchors, new_rows):
    """Cached October15 outcomes for original/no_trace; new rows for selectors and oracle."""
    if [r["task_id"] for r in anchors] != task_ids:
        raise ValueError("anchor_task_order")
    byid = {}
    for row in new_rows:
        if row["task_id"] in byid or row["task_id"] not in task_ids:
            raise ValueError("duplicate_or_foreign_score")
        if set(row["outcomes"]) != set(SELECTORS + (ORACLE,)) or any(v not in STATES for v in row["outcomes"].values()):
            raise ValueError("invalid_new_outcomes")
        byid[row["task_id"]] = row["outcomes"]
    out = []
    for anchor in anchors:
        tid = anchor["task_id"]
        cached = {arm: anchor["arms"][arm]["outcome"] for arm in ANCHORS}
        if any(v not in STATES for v in cached.values()):
            raise ValueError("invalid_anchor_outcome")
        if tid == INVALID_REFERENCE and set(cached.values()) != {"unknown"}:
            raise ValueError("old_unknown_changed")
        new = byid.get(tid, dict.fromkeys(SELECTORS + (ORACLE,), "unknown"))
        if tid == INVALID_REFERENCE and set(new.values()) != {"unknown"}:
            raise ValueError("cached_invalid_reference_repaired")
        out.append({"task_id": tid, "outcomes": dict(cached, **new)})
    return out


def _percentile(values, q):
    values = sorted(values)
    p = (len(values) - 1) * q
    j = int(p)
    return values[j] + (values[min(j + 1, len(values) - 1)] - values[j]) * (p - j)


def aggregate(task_ids, rows, replicates=10000, seed=20261018):
    """Full-48 accuracy bounds and paired identification bounds; unknowns kept."""
    if len(task_ids) != 48 or len(set(task_ids)) != 48:
        raise ValueError("full48_required")
    if replicates != 10000 or seed != 20261018:
        raise ValueError("frozen_bootstrap_required")
    byid = {}
    for row in rows:
        if row["task_id"] not in task_ids or row["task_id"] in byid:
            raise ValueError("duplicate_or_foreign_score")
        if set(row["outcomes"]) != set(ARMS) or any(v not in STATES for v in row["outcomes"].values()):
            raise ValueError("invalid_outcomes")
        byid[row["task_id"]] = row["outcomes"]
    full = [byid.get(t, dict.fromkeys(ARMS, "unknown")) for t in task_ids]
    accuracy = {}
    for arm in ARMS:
        counts = {s: sum(r[arm] == s for r in full) for s in STATES}
        accuracy[arm] = dict(counts, bounds=[counts["success"] / 48, (counts["success"] + counts["unknown"]) / 48])
    accuracy[ORACLE]["role"] = "diagnostic only; not a selected accuracy"
    intervals = {"success": (1, 1), "failure": (0, 0), "unknown": (0, 1)}
    rng = random.Random(seed)
    draws = [rng.choices(range(48), k=48) for _ in range(replicates)]  # shared by every contrast
    contrasts = {}
    for treated, control, role in CONTRASTS:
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
        contrasts[treated + "_minus_" + control] = {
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
    return {"denominator": 48, "received_rows": len(rows), "accuracy": accuracy, "contrasts": contrasts,
            "task_results": [{"task_id": t, "outcomes": o} for t, o in zip(task_ids, full)],
            "scope": "adaptive exposed development; anchors cached from October15; equal output-token ceiling, not equal FLOPs"}
