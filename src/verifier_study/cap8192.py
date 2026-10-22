"""Pure schedule, validation and decisions for the 8192 output-token comparison.

Two arms on the 48 development tasks, task-major so that an interrupted session
leaves complete pairs: for each task, one thinking call capped at 8192 (same
input and seed as the October15 `original` call, which was capped at 4096), then
nonthinking pool calls that continue the sealed c1 pool from 4096 to 8192 output
tokens. No model calls, candidate execution or hidden data here.
"""
from __future__ import annotations

from .bigcode_budget import seed_for
from .iid_pool import SELECTORS, select

REASONING, POOL = 'reasoning', 'iid'


def _per_task(prefix, rows):
    pool, reasoning = {}, {}
    for row in list(prefix) + list(rows):
        if row['arm'] == POOL:
            pool.setdefault(row['task_id'], []).append(row)
        elif row['arm'] == REASONING:
            reasoning.setdefault(row['task_id'], []).append(row)
        else:
            raise ValueError('unknown_arm')
    return pool, reasoning


def next_call(cfg, task_ids, prefix, rows):
    """Task-major: the task's thinking call, then its pool calls until 8192 tokens or the call cap.

    `prefix` holds the sealed c1 pool rows and every row (or charged lost call) of earlier
    sessions; `rows` holds this session's rows. A lost call is never reissued: it is a
    prefix entry with `lost: true`, charged at its max_new_tokens.
    """
    limits = cfg['limits']
    pool, reasoning = _per_task(prefix, rows)
    for tid in task_ids:
        if tid not in reasoning:
            return {'task_id': tid, 'arm': REASONING, 'call_index': 0,
                    'seed': seed_for(cfg, tid, REASONING, 0), 'max_new_tokens': limits['reasoning_output']}
        samples = pool.get(tid, [])
        spent = sum(r['output_tokens'] for r in samples)
        remaining = limits['pool_output_per_task'] - spent
        if remaining > 0 and len(samples) < limits['pool_calls_per_task']:
            return {'task_id': tid, 'arm': POOL, 'call_index': len(samples),
                    'seed': seed_for(cfg, tid, POOL, len(samples)),
                    'max_new_tokens': min(limits['pool_call_output'], remaining)}
    return None


def validate_prefix(cfg, task_ids, c1_rows):
    """The sealed c1 pool must be complete at 4096 for every task, in call-index order per task."""
    pool, reasoning = _per_task(c1_rows, [])
    if reasoning or set(pool) != set(task_ids):
        raise ValueError('c1_prefix_tasks')
    for tid in task_ids:
        samples = pool[tid]
        if [r['call_index'] for r in samples] != list(range(len(samples))):
            raise ValueError('c1_prefix_order:' + tid)
        if sum(r['output_tokens'] for r in samples) != cfg['limits']['c1_output_per_task']:
            raise ValueError('c1_prefix_not_full:' + tid)
        for r in samples:
            if r['seed'] != seed_for(cfg, tid, POOL, r['call_index']):
                raise ValueError('c1_prefix_seed:' + tid)


def validate_rows(cfg, task_ids, prefix, rows):
    """Replay the schedule; each new row must be the next scheduled call, charged honestly."""
    done = []
    for row in rows:
        expected = next_call(cfg, task_ids, prefix, done)
        if expected is None or any(row.get(k) != v for k, v in expected.items()):
            raise ValueError('invalid_call_order_or_budget')
        ids = row.get('output_ids')
        if not isinstance(ids, list) or not all(type(v) is int and v >= 0 for v in ids):
            raise ValueError('invalid_output_ids')
        if row.get('output_tokens') != len(ids) or not 1 <= len(ids) <= expected['max_new_tokens']:
            raise ValueError('invalid_token_charge')
        if row.get('wall_seconds', -1) < 0:
            raise ValueError('invalid_cost')
        done.append(row)
    limits = cfg['limits']
    if len(rows) > limits['max_new_calls'] or sum(r['output_tokens'] for r in rows) > limits['max_new_output_tokens']:
        raise ValueError('global_budget_exceeded')


def lost_entry(cfg, task_ids, prefix, done, active):
    """A call that an earlier session started but never recorded: charged at its cap, never reissued."""
    expected = next_call(cfg, task_ids, prefix, done)
    if expected is None or any(active.get(k) != v for k, v in expected.items()):
        raise ValueError('active_call_not_next_scheduled')
    return dict(expected, lost=True, output_ids=None, output_tokens=expected['max_new_tokens'],
                selection={'eligible': False, 'reason': 'lost_call', 'code': ''})


def decisions(cfg, task_ids, prefix, rows):
    """Thinking answer and the three sealed pool selectors over c1 + extension, per task."""
    validate_rows(cfg, task_ids, prefix, rows)
    limits = cfg['limits']
    pool, reasoning = _per_task(prefix, rows)
    out = []
    for tid in task_ids:
        think = reasoning.get(tid, [])
        if not think:
            entry = {'status': 'generation_incomplete', 'code': None}
        elif think[0].get('lost'):
            entry = {'status': 'lost_call', 'code': None}
        elif think[0].get('resource_limited'):
            # Cut by the wall or recorded while memory spilled: an infrastructure outcome, scored unknown.
            entry = {'status': 'resource_limited', 'code': None}
        elif think[0]['selection']['eligible']:
            entry = {'status': 'selected', 'code': think[0]['selection']['code']}
        else:
            entry = {'status': 'no_eligible_candidate', 'code': None, 'reason': think[0]['selection']['reason']}
        out.append(dict(entry, task_id=tid, selector='reasoning8192'))
        samples = sorted(pool.get(tid, []), key=lambda r: r['call_index'])
        spent = sum(r['output_tokens'] for r in samples)
        complete = spent >= limits['pool_output_per_task'] or len(samples) >= limits['pool_calls_per_task']
        chosen = select(cfg, tid, {'samples': samples, 'complete': complete})
        lost = [r['call_index'] for r in samples if r.get('lost') or r.get('resource_limited')]
        if lost:
            # A lost or resource-limited sample could have been chosen: S2/S3 are unknown; S1 only if
            # the loss precedes its pick.
            status = 'lost_call' if any(r.get('lost') for r in samples) else 'resource_limited'
            for name in SELECTORS:
                pick = chosen[name]['selected_call_index']
                if name != 's1_first_eligible' or pick is None or min(lost) < pick:
                    chosen[name] = {'status': status, 'selected_call_index': None, 'code': None}
        for name in SELECTORS:
            out.append(dict(chosen[name], task_id=tid, selector=name, pool_complete=complete,
                            pool_samples=len(samples), pool_output_tokens=spent, pool_lost_calls=len(lost)))
    return out


def pool_manifest(task_ids, prefix, rows):
    """Every eligible pool candidate at 8192, for the oracle diagnostic."""
    import hashlib
    pool, _ = _per_task(prefix, rows)
    items = []
    for tid in task_ids:
        for r in sorted(pool.get(tid, []), key=lambda r: r['call_index']):
            if r['selection']['eligible']:
                code = r['selection']['code']
                items.append({'task_id': tid, 'call_index': r['call_index'],
                              'code_sha256': hashlib.sha256(code.encode()).hexdigest(), 'code': code})
    return items
