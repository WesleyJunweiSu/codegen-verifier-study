"""Sensitivity bounds for unknown outcomes under an unknown mixture of missingness.

Saved-data analysis only: no model calls, no program execution.

Adapted, in a simplified covariate-free form, from the framing of Rubinstein,
Agniel, Han, Horvitz-Lennon and Normand, "Bounding causal effects with an unknown
mixture of informative and non-informative missingness" (arXiv:2411.16902).
Every unknown task-arm cell is either non-informative (its success probability
equals the observed success rate of the same arm in the same stratum) or
informative (any value in [0, 1]). Which cells are informative is unknown; the
sensitivity parameter ``lam`` caps their share at ``floor(lam * eligible)``.
``lam = 0`` gives the stratified missing-at-random point estimate and ``lam = 1``
recovers the existing worst-case identification bounds. The bounds are sharp
for this model because the extreme arrangement assigns the informative label to
the cells whose worst-case value moves the estimate most.

The stratum of an unknown cell in a paired contrast is the observed outcome of
the other arm on the same task; when that is unknown too, the stratum is the
arm's pooled observed rate. A cell with no observed rate in either stratum is
always treated as informative.
"""
import math
import random

OUTCOMES = ('success', 'failure', 'unknown')


def _value(cell):
    outcome = cell['outcome']
    if outcome not in OUTCOMES:
        raise ValueError('unexpected outcome: %r' % (outcome,))
    return None if outcome == 'unknown' else (1.0 if outcome == 'success' else 0.0)


def _rate(values):
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def paired_cells(matrix, left, right):
    """Return [(task_id, left_cell, right_cell)] in matrix order; every task kept."""
    rows = []
    for row in matrix:
        arms = row['arms']
        if left not in arms or right not in arms:
            raise ValueError('task %s lacks arm %s or %s' % (row['task_id'], left, right))
        rows.append((row['task_id'], arms[left], arms[right]))
    if len({r[0] for r in rows}) != len(rows):
        raise ValueError('duplicate task ids')
    if not rows:
        raise ValueError('empty matrix')
    return rows


def _mar_means(rows, side):
    """MAR imputation for each unknown cell of one arm, stratified by the other arm."""
    own = [_value(r[side]) for r in rows]
    other = [_value(r[2 if side == 1 else 1]) for r in rows]
    pooled = _rate(own)
    strata = {s: _rate([v for v, o in zip(own, other) if o == s]) for s in (0.0, 1.0)}
    means = []
    for v, o in zip(own, other):
        if v is not None:
            means.append(None)
            continue
        m = strata.get(o) if o is not None else None
        means.append(m if m is not None else pooled)
    return own, means


def contrast_bounds(matrix, left, right, lam, eligible_reasons=None):
    """Bounds on full-cohort accuracy(left) - accuracy(right) at sensitivity ``lam``.

    ``eligible_reasons``: reasons whose unknown cells may be informative; None means
    every unknown cell is eligible. Ineligible unknown cells are forced to MAR
    (unless no observed rate exists, in which case they stay worst-case).
    """
    if not 0.0 <= lam <= 1.0:
        raise ValueError('lam must be in [0, 1]')
    rows = paired_cells(matrix, left, right)
    n = len(rows)
    total = 0.0
    up_gain, down_gain, forced_up, forced_down = [], [], 0.0, 0.0
    for side, sign in ((1, 1.0), (2, -1.0)):
        own, means = _mar_means(rows, side)
        for r, v, m in zip(rows, own, means):
            if v is not None:
                total += sign * v
                continue
            cell = r[side]
            if m is None:
                # No observed rate: worst case regardless of lam.
                forced_up += 1.0 if sign > 0 else 0.0
                forced_down += 0.0 if sign > 0 else -1.0
                continue
            total += sign * m
            if eligible_reasons is not None and cell.get('reason') not in eligible_reasons:
                continue
            # Moving an informative cell to its extreme value.
            up_gain.append((1.0 - m) if sign > 0 else m)
            down_gain.append(m if sign > 0 else (1.0 - m))
    k = int(math.floor(lam * len(up_gain) + 1e-12))
    up = sum(sorted(up_gain, reverse=True)[:k])
    down = sum(sorted(down_gain, reverse=True)[:k])
    return {'lam': lam, 'tasks': n, 'eligible_unknown_cells': len(up_gain), 'informative_cells': k,
            'lower': (total + forced_down - down) / n, 'upper': (total + forced_up + up) / n}


def arm_bounds(matrix, arm, lam, eligible_reasons=None):
    """Full-cohort accuracy bounds for one arm (pooled MAR imputation)."""
    values = [_value(r['arms'][arm]) for r in matrix]
    reasons = [r['arms'][arm].get('reason') for r in matrix]
    pooled = _rate(values)
    n = len(values)
    known = sum(v for v in values if v is not None)
    missing = [(v, why) for v, why in zip(values, reasons) if v is None]
    if pooled is None:
        return {'lam': lam, 'lower': 0.0, 'upper': 1.0, 'tasks': n}
    eligible = [w for _, w in missing if eligible_reasons is None or w in eligible_reasons]
    k = int(math.floor(lam * len(eligible) + 1e-12))
    base = known + pooled * len(missing)
    return {'lam': lam, 'tasks': n, 'lower': (base - k * pooled) / n, 'upper': (base + k * (1 - pooled)) / n}


def breakdown_lambda(matrix, left, right, grid, eligible_reasons=None):
    """Smallest grid value whose interval contains zero; None if none does."""
    for lam in sorted(grid):
        b = contrast_bounds(matrix, left, right, lam, eligible_reasons)
        if b['lower'] <= 0.0 <= b['upper']:
            return lam
    return None


def bootstrap_endpoints(matrix, left, right, lam, replicates, seed, eligible_reasons=None):
    """Task bootstrap of the bound endpoints; descriptive sensitivity, not a CI guarantee."""
    rng = random.Random(seed)
    lows, highs = [], []
    n = len(matrix)
    for _ in range(replicates):
        sample = []
        for i in range(n):
            row = matrix[rng.randrange(n)]
            sample.append({'task_id': '%s#%d' % (row['task_id'], i), 'arms': row['arms']})
        b = contrast_bounds(sample, left, right, lam, eligible_reasons)
        lows.append(b['lower'])
        highs.append(b['upper'])
    lows.sort()
    highs.sort()
    return {'replicates': replicates, 'seed': seed,
            'lower_2_5': lows[int(0.025 * (replicates - 1))],
            'upper_97_5': highs[int(math.ceil(0.975 * (replicates - 1)))]}


def sensitivity_curve(matrix, left, right, grid, eligible_reasons=None):
    return [contrast_bounds(matrix, left, right, lam, eligible_reasons) for lam in grid]
