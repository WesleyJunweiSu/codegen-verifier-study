"""Pure trace boundaries and token interventions; never execute generated code."""
import hashlib

ARMS = ('observed_trace', 'no_trace', 'half_trace', 'filler_trace')


def source_trace(raw, completed):
    assert ('</think>' in raw) == completed, 'Source completion flag mismatch'
    trace = raw.split('</think>', 1)[0]
    if trace.startswith('<think>\n'):
        trace = trace[len('<think>\n'):]
    assert trace and '<|im_end|>' not in trace and '<think>' not in trace
    return trace


def intervention(ids, arm, filler_id):
    assert arm in ARMS and ids
    if arm == 'no_trace': return []
    if arm == 'half_trace': return ids[:len(ids)//2]
    if arm == 'filler_trace': return [filler_id] * len(ids)
    return list(ids)


def seed_for(tid):
    return int(hashlib.sha256(f'trace-replay:20261004:{tid}'.encode()).hexdigest()[:8], 16)


def input_digest(ids):
    import json
    return hashlib.sha256(json.dumps(ids, separators=(',', ':')).encode()).hexdigest()


def validate_rows(rows, inputs, cap):
    expected = {(r['task_id'], r['sample_index']):r for r in inputs}
    assert len(expected) == len(inputs)
    keys = [(r['task_id'], r['sample_index']) for r in rows]
    assert len(keys) == len(set(keys)), 'Duplicate generation key'
    for r in rows:
        p = expected[r['task_id'], r['sample_index']]
        assert r['seed'] == p['seed'] and r['arm'] == p['arm']
        assert r['input_ids_sha256'] == input_digest(p['input_ids'])
        assert r['input_tokens'] == len(p['input_ids'])
        assert 0 < r['output_tokens'] <= cap
        assert len(r['output_ids']) == r['output_tokens']
