"""Offline evaluation of a conformal stop-or-switch policy on fixed samples (task A, phase 2).

Saved-data only: no model calls and no program execution. Every outcome comes
from an already scored artifact.

At decision time t each task's reasoning trace either continues or switches:

- continue: the trace keeps thinking up to 3072 tokens and then answers within
  1024, which is exactly the October15 ``reserved`` arm (its thinking stage is a
  prefix replay of the same trace, same input and seed), so the reserved outcome
  is the continue-branch outcome;
- switch: the first t thinking tokens are discarded and the remaining
  ``total - t`` output tokens go to the task's iid pool samples in recorded call
  order; the frozen S2 selector picks among the samples that fit.

A sample that does not fit the remaining budget would be cut at it. Its cut
version is treated as ineligible (conservative; re-gating the cut text needs the
tokenizer) and its consumed tokens are charged. Samples that fit are identical
to the recorded ones because each call has its own seed and the cap only binds
at the end.

Bounds: for policy minus reserved, continued tasks contribute exactly zero (the
two outcomes are one quantity). Other contrasts bound the two arms
independently, which is valid but can be wider than sharp when a switched task
selects the same candidate as the full-pool S2. If the recorded pool stopped before the remaining budget was used
and the pool is not complete, the switched outcome is unknown.
"""
import hashlib

from verifier_study.iid_pool import select
from verifier_study.iid_pool_scoring import INVALID_REFERENCE
from verifier_study.missingness_sensitivity import contrast_bounds

STATES = ('success', 'failure', 'unknown')


def budget_subset(samples, budget, pool_complete):
    """Samples in call order that fit ``budget``; returns (subset, charged_tokens, determined)."""
    subset, spent = [], 0
    for sample in sorted(samples, key=lambda s: s['call_index']):
        size = sample['output_tokens']
        if spent + size <= budget:
            subset.append(sample)
            spent += size
            if spent == budget:
                return subset, spent, True
            continue
        return subset, budget, True  # cut sample: ineligible, consumes the rest
    return subset, spent, bool(pool_complete)


def switched_outcome(cfg, task_id, samples, budget, pool_complete, states):
    """S2 on the budget subset -> (outcome, detail)."""
    subset, charged, determined = budget_subset(samples, budget, pool_complete)
    if task_id == INVALID_REFERENCE:
        return 'unknown', {'reason': 'invalid_reference', 'charged_tokens': charged, 'samples': len(subset)}
    if not determined:
        return 'unknown', {'reason': 'pool_incomplete_for_budget', 'charged_tokens': charged, 'samples': len(subset)}
    choice = select(cfg, task_id, {'samples': subset, 'complete': True})['s2_ast_cluster']
    detail = {'charged_tokens': charged, 'samples': len(subset), 'selected_call_index': choice['selected_call_index']}
    if choice['status'] == 'no_eligible_candidate':
        return 'failure', dict(detail, reason='no_eligible_candidate')
    digest = hashlib.sha256(choice['code'].encode()).hexdigest()
    outcome = states.get(digest, 'unknown')
    return outcome, dict(detail, reason='scored' if outcome != 'unknown' else 'candidate_not_scored', code_sha256=digest)


def evaluate(cfg, task_ids, switch, anchors, pools, states, t, total=4096, reserved_tokens=None):
    """Per-task policy outcomes and paired contrasts against the fixed allocations.

    switch: task_id -> bool (cross-fitted conformal decision at t)
    anchors: task_id -> {'reserved': cell, 'original': cell, 'pool_s2': cell}
    pools: task_id -> {'samples': [...], 'complete': bool}
    states: task_id -> code_sha256 -> scored state of that task's pool candidates
    """
    rows = []
    for tid in task_ids:
        if switch.get(tid):
            outcome, detail = switched_outcome(cfg, tid, pools[tid]['samples'], total - t, pools[tid]['complete'], states.get(tid, {}))
            tokens = t + detail['charged_tokens']
            cell = {'outcome': outcome, 'reason': detail['reason']}
            branch = 'switch'
        else:
            cell = dict(anchors[tid]['reserved'])
            detail, branch = {}, 'continue'
            tokens = None if reserved_tokens is None else reserved_tokens.get(tid)
        rows.append({'task_id': tid, 'branch': branch, 'output_tokens': tokens, 'detail': detail,
                     'arms': {'policy': cell, 'reserved': anchors[tid]['reserved'], 'original': anchors[tid]['original'],
                              'pool_s2': anchors[tid]['pool_s2']}})
    contrasts = {}
    for right, role in (('reserved', 'primary'), ('pool_s2', 'secondary'), ('original', 'secondary')):
        cells = {a: {b: 0 for b in STATES} for a in STATES}
        matrix = []
        for r in rows:
            cells[r['arms']['policy']['outcome']][r['arms'][right]['outcome']] += 1
            arms = r['arms']
            if right == 'reserved' and r['branch'] == 'continue':
                # Same outcome by construction: the difference is exactly zero even when unknown.
                same = {'outcome': 'failure', 'reason': 'identical_by_construction'}
                arms = {'policy': same, 'reserved': same}
            matrix.append({'task_id': r['task_id'], 'arms': arms})
        contrasts['policy_minus_' + right] = {
            'role': role, 'matrix': cells,
            'known_wins': cells['success']['failure'], 'known_losses': cells['failure']['success'],
            'worst_case_bounds': [contrast_bounds(matrix, 'policy', right, 1.0)[k] for k in ('lower', 'upper')],
            'mar_point': contrast_bounds(matrix, 'policy', right, 0.0)['lower']}
    accuracy = {arm: {s: sum(r['arms'][arm]['outcome'] == s for r in rows) for s in STATES}
                for arm in ('policy', 'reserved', 'pool_s2', 'original')}
    return {'decision_time': t, 'total_budget': total, 'tasks': len(rows),
            'switched_tasks': sum(r['branch'] == 'switch' for r in rows),
            'accuracy': accuracy, 'contrasts': contrasts, 'rows': rows}
