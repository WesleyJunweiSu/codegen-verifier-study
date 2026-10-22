"""Reasoning traces as time-to-event data, and a conformal stop-or-switch bound.

Saved-data analysis only: reads stored output token IDs, no model calls, no
program execution and no correctness labels.

Event: the first closing-think token (time = its 1-based position). Censoring:
the trace stopped without that token, at its length. A trace that hits its
``max_new_tokens`` cap is administratively censored, and the cap is set by the
run design independently of the trace. Other stops (soft wall clock, EOS
without closing) are recorded with their kind and are not treated as
administrative.

Decision at time ``t`` for a trace still thinking: a one-sided split-conformal
lower predictive bound ``L`` on ``min(T, horizon)`` among traces still at risk
at ``t``, following the conformalized survival construction of Candes, Lei and
Ren (2023) and the history-aware, survivor-conditional coverage target of
Wang, Levis, Yang and Han (arXiv:2605.06581). Calibration is Mondrian (within bins of
the history feature), giving bin-conditional coverage in the spirit of
group-conditional conformal inference. Calibration uses only traces
whose cap is at least ``horizon`` (so ``min(T, horizon)`` is observed). Because
caps are assigned by design and independently of the trace, the censoring
weights are constant within that subset and the weighted conformal quantile
reduces to the unweighted one. Traces stopped for other reasons before
``horizon`` are excluded and counted; if those stops depend on trace history,
the guarantee needs a modelled censoring weight (history-aware IPCW), which is
not implemented here.

Guarantee (finite sample, marginal over exchangeable traces):
P(min(T, horizon) >= L | T > t) >= 1 - alpha. "Switch" means L >= budget:
with that guarantee the trace is unlikely to close before the budget.
"""
import hashlib
import math


def first_close(ids, close_id):
    try:
        return ids.index(close_id) + 1
    except ValueError:
        return None


def trace_record(record, source, open_id, close_id):
    """One reasoning record -> event/censoring row, or None if not a thinking trace."""
    ids = record.get('output_ids') or []
    if not ids or ids[0] != open_id:
        return None
    cap = record['max_new_tokens']
    close = first_close(ids, close_id)
    if close is not None:
        kind, time, observed = 'closed', close, True
    else:
        time, observed = len(ids), False
        if len(ids) >= cap:
            kind = 'cap'
        elif record.get('soft_time_limit_reached'):
            kind = 'soft_wall'
        elif record.get('eos_seen'):
            kind = 'eos_unclosed'
        else:
            kind = 'other_stop'
    return {'task_id': record['task_id'], 'seed': record['seed'], 'input_sha256': record['input_ids_sha256'],
            'input_tokens': record['input_tokens'], 'source': source, 'cap': cap, 'time': time,
            'observed': observed, 'kind': kind, 'ids': ids}


def deduplicate(traces):
    """Merge rows with the same input and seed; keep the longest and check prefixes agree."""
    groups = {}
    for row in traces:
        groups.setdefault((row['input_sha256'], row['seed']), []).append(row)
    kept, report = [], {'rows': len(traces), 'unique': len(groups), 'merged': 0, 'prefix_inconsistent': []}
    for key, rows in groups.items():
        rows = sorted(rows, key=lambda r: (-len(r['ids']), r['source']))
        best = rows[0]
        for other in rows[1:]:
            report['merged'] += 1
            n = len(other['ids'])
            if best['ids'][:n] != other['ids']:
                report['prefix_inconsistent'].append({'task_id': best['task_id'], 'seed': best['seed'],
                                                      'sources': [best['source'], other['source']]})
        kept.append(best)
    kept.sort(key=lambda r: (r['task_id'], r['seed']))
    return kept, report


def repeat_share(ids, t, window=256, n=4):
    """Share of n-grams in the last ``window`` tokens before t that already occurred earlier."""
    prefix = ids[:t]
    start = max(0, len(prefix) - window)
    seen = set()
    for i in range(0, max(0, start - n + 1)):
        seen.add(tuple(prefix[i:i + n]))
    total = repeated = 0
    for i in range(start, len(prefix) - n + 1):
        gram = tuple(prefix[i:i + n])
        total += 1
        if gram in seen:
            repeated += 1
        seen.add(gram)
    return repeated / total if total else 0.0


def at_risk(traces, t):
    """Traces known to be still thinking after t tokens."""
    return [r for r in traces if r['time'] > t]


def kaplan_meier(traces, horizon):
    """Product-limit curve of time to first close, with at-risk counts, up to horizon."""
    times = sorted({r['time'] for r in traces if r['observed'] and r['time'] <= horizon})
    survival, curve = 1.0, []
    for time in times:
        risk = sum(1 for r in traces if r['time'] >= time)
        events = sum(1 for r in traces if r['observed'] and r['time'] == time)
        survival *= 1 - events / risk
        curve.append({'time': time, 'at_risk': risk, 'events': events, 'survival': survival})
    return curve


def label(row, horizon):
    """min(T, horizon) when identified from the row, else None."""
    if row['observed']:
        return min(row['time'], horizon)
    if row['time'] >= horizon:
        return horizon
    return None


def fit_predictor(train, t, bins=3):
    """Bin of the repeat share at t (training terciles) and the bin median of min(T, horizon).

    Returns predict(ids) -> (bin, median); the pooled median fills empty bins.
    """
    rows = [(repeat_share(r['ids'], t), r['_y']) for r in train]
    if not rows:
        return None
    xs = sorted(x for x, _ in rows)
    cuts = [xs[min(len(xs) - 1, int(len(xs) * k / bins))] for k in range(1, bins)]

    def bin_of(x):
        return sum(x > c for c in cuts)

    def median(values):
        values = sorted(values)
        return values[(len(values) - 1) // 2]

    pooled = median([y for _, y in rows])
    per_bin = {}
    for x, y in rows:
        per_bin.setdefault(bin_of(x), []).append(y)
    medians = {b: median(v) for b, v in per_bin.items()}

    def predict(ids):
        b = bin_of(repeat_share(ids, t))
        return b, medians.get(b, pooled)
    return predict


def conformal_lower_bound(predict, calibration, test_ids, t, alpha):
    """Mondrian split-conformal lower bound on min(T, horizon) for one trace at risk at t.

    Calibration scores come only from calibration traces in the test trace's bin, so the
    guarantee holds within each bin (group-conditional coverage) and hence marginally.
    """
    group, centre = predict(test_ids)
    scores = []
    for r in calibration:
        g, c = predict(r['ids'])
        if g == group:
            scores.append(c - r['_y'])
    scores.sort()
    n = len(scores)
    rank = math.ceil((n + 1) * (1 - alpha))
    if n == 0 or rank > n:
        return t  # trivial: only T > t is known
    return max(t, centre - scores[rank - 1])


def fold_of(task_id, folds):
    return int(hashlib.sha256(task_id.encode()).hexdigest(), 16) % folds


def cross_fit(traces, t, horizon, budget, alpha, folds=2):
    """Per-trace bounds at decision time t. Train on other folds; calibrate within the fold minus the task."""
    risk = at_risk(traces, t)
    usable, excluded = [], []
    for row in risk:
        y = label(row, horizon)
        if y is None:
            excluded.append({'task_id': row['task_id'], 'kind': row['kind'], 'time': row['time']})
            continue
        usable.append(dict(row, _y=y, _fold=fold_of(row['task_id'], folds)))
    decisions = []
    for k in range(folds):
        train = [r for r in usable if r['_fold'] != k]
        predict = fit_predictor(train, t)
        for row in (r for r in usable if r['_fold'] == k):
            calibration = [r for r in usable if r['_fold'] == k and r['task_id'] != row['task_id']]
            if predict is None:
                bound = t
            else:
                bound = conformal_lower_bound(predict, calibration, row['ids'], t, alpha)
            decisions.append({'task_id': row['task_id'], 'seed': row['seed'], 'bound': bound,
                              'switch': bound >= budget, 'closed_before_budget': row['_y'] < budget,
                              'calibration_size': len(calibration), 'train_size': len(train)})
    switched = [d for d in decisions if d['switch']]
    return {'decision_time': t, 'horizon': horizon, 'budget': budget, 'alpha': alpha,
            'at_risk': len(risk), 'usable': len(usable), 'excluded_non_administrative': excluded,
            'switch_decisions': len(switched),
            'premature_switches': sum(d['closed_before_budget'] for d in switched),
            'continued_and_did_not_close': sum(not d['closed_before_budget'] for d in decisions if not d['switch']),
            'nontrivial_bounds': sum(d['bound'] > t for d in decisions),
            'decisions': decisions}
