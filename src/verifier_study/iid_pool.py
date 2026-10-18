"""Pure schedule, validation and selection for the budget-matched iid pool.

No model calls, no candidate execution, no hidden data. The generator in
scripts/iid_pool.py owns I/O; everything here is a function of the frozen
config, the task order, the cached parent samples and the new journal rows.
"""
from __future__ import annotations

import ast
import hashlib
import warnings

from .bigcode_budget import seed_for

ARM = 'iid'
SELECTORS = ('s1_first_eligible', 's2_ast_cluster', 's3_seeded_random')


def _spent(cached, rows):
    used, counts = {}, {}
    for row in list(cached) + list(rows):
        used[row['task_id']] = used.get(row['task_id'], 0) + row['output_tokens']
        counts[row['task_id']] = counts.get(row['task_id'], 0) + 1
    return used, counts


def next_call(cfg, task_ids, cached, rows):
    """Round-major: every task gets sample i before any task gets sample i+1.

    An interruption therefore leaves pools of nearly equal depth rather than a
    few deep pools and many empty ones.
    """
    limits = cfg['limits']
    used, counts = _spent(cached, rows)
    for index in range(limits['calls_per_task']):
        for tid in task_ids:
            remaining = limits['output_per_task'] - used.get(tid, 0)
            if counts.get(tid, 0) == index and remaining > 0:
                return {'task_id': tid, 'arm': ARM, 'call_index': index,
                        'seed': seed_for(cfg, tid, ARM, index), 'max_new_tokens': remaining}
    return None


def validate_cached(cfg, task_ids, cached):
    """Cached parent samples must be exactly the index-0 calls this schedule would make."""
    seen = set()
    for row in cached:
        tid = row['task_id']
        if tid not in task_ids or tid in seen or row.get('arm') != ARM or row.get('call_index') != 0:
            raise ValueError('cached_row_not_index0:' + str(tid))
        if row.get('seed') != seed_for(cfg, tid, ARM, 0) or row.get('max_new_tokens') != cfg['limits']['output_per_task']:
            raise ValueError('cached_row_seed_or_budget:' + tid)
        if row.get('output_tokens') != len(row.get('output_ids') or []) or not 1 <= row['output_tokens'] <= cfg['limits']['output_per_task']:
            raise ValueError('cached_row_token_charge:' + tid)
        seen.add(tid)


def validate_rows(cfg, task_ids, cached, rows):
    """Replay the schedule; every new row must be the next scheduled call, charged honestly."""
    validate_cached(cfg, task_ids, cached)
    prefix = []
    for row in rows:
        expected = next_call(cfg, task_ids, cached, prefix)
        if expected is None or any(row.get(k) != v for k, v in expected.items()):
            raise ValueError('invalid_call_order_or_budget')
        ids = row.get('output_ids')
        if not isinstance(ids, list) or not all(type(v) is int and v >= 0 for v in ids):
            raise ValueError('invalid_output_ids')
        if row.get('output_tokens') != len(ids) or not 1 <= len(ids) <= expected['max_new_tokens']:
            raise ValueError('invalid_token_charge')
        if row.get('wall_seconds', -1) < 0:
            raise ValueError('invalid_cost')
        prefix.append(row)
    limits = cfg['limits']
    if len(rows) > limits['max_new_calls'] or sum(r['output_tokens'] for r in rows) > limits['max_new_output_tokens']:
        raise ValueError('global_budget_exceeded')


def pool(cfg, task_ids, cached, rows):
    """Per task: all samples in call-index order and whether the pool is finished."""
    validate_rows(cfg, task_ids, cached, rows)
    limits = cfg['limits']
    result = {}
    for tid in task_ids:
        samples = sorted([r for r in list(cached) + list(rows) if r['task_id'] == tid], key=lambda r: r['call_index'])
        spent = sum(r['output_tokens'] for r in samples)
        result[tid] = {'samples': samples, 'output_tokens': spent,
                       'complete': len(samples) >= limits['calls_per_task'] or spent >= limits['output_per_task']}
    return result


def _strip_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(getattr(first, 'value', None), ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return tree


def normalized_ast(code):
    """Comments, docstrings and formatting removed; identifiers kept. None if unparsable."""
    try:
        with warnings.catch_warnings():  # candidate code often has invalid escapes such as '\\W'
            warnings.simplefilter('ignore', SyntaxWarning)
            return ast.dump(_strip_docstrings(ast.parse(code)), include_attributes=False)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _choice(status, sample=None, **extra):
    return dict({'status': status, 'selected_call_index': None if sample is None else sample['call_index'],
                 'code': None if sample is None else sample['selection']['code']}, **extra)


def select(cfg, task_id, entry):
    """All three prespecified selectors for one task's pool.

    S1 is fixed as soon as an eligible sample exists, because later samples
    cannot change the first one. S2 and S3 depend on the whole pool and are
    `generation_incomplete` (scored unknown) until the pool is finished.
    """
    samples, complete = entry['samples'], entry['complete']
    eligible = [s for s in samples if s['selection']['eligible']]
    out = {}
    if eligible:
        out['s1_first_eligible'] = _choice('selected', eligible[0])
    else:
        out['s1_first_eligible'] = _choice('no_eligible_candidate' if complete else 'generation_incomplete')
    if not complete:
        out['s2_ast_cluster'] = _choice('generation_incomplete')
        out['s3_seeded_random'] = _choice('generation_incomplete')
        return out
    if not eligible:
        out['s2_ast_cluster'] = _choice('no_eligible_candidate')
        out['s3_seeded_random'] = _choice('no_eligible_candidate')
        return out
    clusters = {}
    for sample in eligible:
        key = normalized_ast(sample['selection']['code']) or ('unparsable', sample['call_index'])
        clusters.setdefault(key, []).append(sample)
    # Largest cluster; ties go to the cluster whose first member has the lowest call index.
    best = min(clusters.values(), key=lambda group: (-len(group), group[0]['call_index']))
    out['s2_ast_cluster'] = _choice('selected', best[0], cluster_size=len(best), clusters=len(clusters))
    pick = seed_for(cfg, task_id, 'selector-s3', 0) % len(eligible)
    out['s3_seeded_random'] = _choice('selected', eligible[pick])
    return out


def decisions(cfg, task_ids, cached, rows):
    pools = pool(cfg, task_ids, cached, rows)
    result = []
    for tid in task_ids:
        entry = pools[tid]
        chosen = select(cfg, tid, entry)
        for name in SELECTORS:
            result.append(dict({'task_id': tid, 'selector': name, 'pool_complete': entry['complete'],
                                'pool_samples': len(entry['samples']), 'pool_output_tokens': entry['output_tokens'],
                                'eligible_samples': sum(1 for s in entry['samples'] if s['selection']['eligible'])},
                               **chosen[name]))
    return result


def pool_manifest(cfg, task_ids, cached, rows):
    """Every eligible candidate, for the complete-pool scoring diagnostic (oracle coverage)."""
    pools = pool(cfg, task_ids, cached, rows)
    items = []
    for tid in task_ids:
        for sample in pools[tid]['samples']:
            if sample['selection']['eligible']:
                code = sample['selection']['code']
                items.append({'task_id': tid, 'call_index': sample['call_index'],
                              'code_sha256': hashlib.sha256(code.encode()).hexdigest(), 'code': code})
    return items
