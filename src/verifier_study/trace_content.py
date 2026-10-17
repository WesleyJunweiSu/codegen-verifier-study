"""Pure exact-ID trace-content controls; no tokenizer/model/task execution."""
import hashlib
import math
from .answer_budget import answer_seed
from .bigcode_budget import digest, extract_and_gate

ARMS = ('saved_prefix', 'filler', 'empty')
NEW_ARMS = ('filler', 'empty')


def split_prefix(base_ids, output_ids, opening, close_id, forced_suffix, newlines, eos):
    prefix = list(output_ids)
    removed = []
    if prefix and prefix[-1] in eos:
        removed = [prefix.pop()]
    # Actual parent template ends at assistant newline. The opening was generated.
    if not opening or prefix[:len(opening)] != opening:
        raise ValueError('generated_opening_not_at_start')
    if prefix.count(opening[0]) != 1:
        raise ValueError('ambiguous_generated_opening')
    body = prefix[len(opening):]
    natural = close_id in body
    if natural:
        if body.count(close_id) != 1 or body[-1] != close_id:
            raise ValueError('closing_not_terminal')
        body = body[:-1]
        closing = [close_id] + list(newlines)
    else:
        closing = list(forced_suffix)
    if closing.count(close_id) != 1 or closing[0] != close_id:
        raise ValueError('invalid_closing_boundary')
    return {'base_ids': list(base_ids), 'opening_ids': list(opening), 'body_ids': body,
            'closing_ids': closing, 'removed_terminal_eos_ids': removed,
            'closure': 'natural' if natural else 'forced',
            'anchor_input_ids': list(base_ids) + list(opening) + body + closing}


def control_ids(parts, arm, filler_id):
    if arm not in NEW_ARMS:
        raise ValueError('unknown_control')
    body = [filler_id] * len(parts['body_ids']) if arm == 'filler' else []
    return parts['base_ids'] + parts['opening_ids'] + body + parts['closing_ids']


def schedule(task_ids):
    calls = []
    for tid in task_ids:
        order = sorted(NEW_ARMS, key=lambda arm: hashlib.sha256(
            (tid + '|' + arm + '|trace-content-20261017').encode()).hexdigest())
        calls.extend({'task_id': tid, 'arm': arm, 'seed': answer_seed(tid),
                      'max_new_tokens': 1024} for arm in order)
    return calls


def validate_rows(plan, inputs, rows):
    if len(rows) > len(plan['schedule']):
        raise ValueError('too_many_calls')
    for expected, row in zip(plan['schedule'], rows):
        if any(row.get(k) != v for k, v in expected.items()):
            raise ValueError('call_order_or_seed_changed')
        inp = inputs[row['task_id'], row['arm']]
        if (row['input_ids_sha256'] != inp['input_ids_sha256']
                or row['input_tokens'] != len(inp['input_ids'])):
            raise ValueError('input_changed')
        output = row['output_ids']
        if (not output or len(output) != row['output_tokens'] or len(output) > 1024
                or any(type(x) is not int or x < 0 for x in output)):
            raise ValueError('invalid_token_charge')
        if (not math.isfinite(row['wall_seconds']) or row['wall_seconds'] < 0
                or row['model'] != plan['model'] or not isinstance(row['raw_output'], str)):
            raise ValueError('invalid_generation_metadata')
        if row['cap_hit'] != (len(output) == 1024) or row['eos_seen'] != (output[-1] in plan['sampling']['eos_token_id']):
            raise ValueError('termination_metadata_changed')
        selected = extract_and_gate(inp['selection_prefix'] + row['raw_output'],
                                    'reasoning', inp['prelude'], inp['entry_point'])
        if row['selection'] != selected:
            raise ValueError('selection_changed')
    if sum(r['output_tokens'] for r in rows) > plan['max_new_output_tokens']:
        raise ValueError('global_output_ceiling')


def decisions(plan, inputs, anchors, rows):
    validate_rows(plan, inputs, rows)
    cache = {a['task_id']: a['decision'] for a in anchors}
    if len(cache) != len(anchors) or set(cache) != set(plan['task_ids']):
        raise ValueError('anchor_cohort_changed')
    bykey = {(r['task_id'], r['arm']): r for r in rows}
    result = []
    for tid in plan['task_ids']:
        anchor = cache[tid]
        if anchor['task_id'] != tid or anchor['arm'] != 'saved_prefix':
            raise ValueError('anchor_identity')
        result.append(anchor)
        for arm in NEW_ARMS:
            row = bykey.get((tid, arm))
            selection = row['selection'] if row else None
            result.append({'task_id': tid, 'arm': arm,
                'code': selection['code'] if selection and selection['eligible'] else None,
                'generation_complete': row is not None, 'selection': selection,
                'source': 'new' if row else 'missing'})
    return result
