#!/usr/bin/env python3
"""8192 output-token comparison on BigCodeBench development48 (card: runs/bigcode-cap8192-20261022).

Per task, task-major: one thinking call capped at 8192 (the October15 `original`
input and seed, which were capped at 4096), then nonthinking calls extending the
sealed c1 pool from 4096 to 8192 output tokens. The schedule runs over several
bounded sessions; session K is its own run directory (`<run_id>-s<K>`), and its
prefix is the sealed c1 pool plus every recorded row of sessions 1..K-1. A call
an earlier session started but never recorded is charged at its cap and never
reissued.

probe                  Owner-approved, before session 1 (GPU, about 15 minutes): one forced 8192-token
                        thinking decode on the longest input; time and memory per 512 tokens only.
prepare   --session K   Pure JSON: hash-check c1, parent inputs and earlier sessions; freeze plan.json,
                        inputs.json and prefix.json for session K. No model.
verify    --session K   Check sources, config and frozen files against the plan.
approve   --session K --by NAME   Owner launch approval bound to the plan hash; commit it before generate.
preflight --session K   Windows host, read-only: verify plus runtime, checkpoint and free GPU memory.
generate  --session K   Windows host only: one BoundedSession; stops at the session limit, at the end of
                        the schedule, or when a call trips the memory/speed guard. No retries. A refusal
                        before the session starts exits 0 with status refused_before_start.
propose-recovery --session K   For a session stopped with no closing record (power loss): write an
                        interruption proposal under recovery-01/ for the owner to review. Never restarts.

Launch through scripts/keep_awake.py and scripts/launch_bounded.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from verifier_study.bigcode_budget import digest  # noqa: E402
from verifier_study.bounded_session import BoundedSession  # noqa: E402
from verifier_study.cap8192 import (POOL, REASONING, decisions, lost_entry, next_call, pool_manifest,  # noqa: E402
                                    validate_prefix, validate_rows)
from verifier_study.journal import append, git, read, rel, rows, save, sha, utc  # noqa: E402

CONFIG = 'configs/cap8192-development.json'
CFG = read(ROOT / CONFIG)
SOURCES = [CONFIG, 'scripts/cap8192.py', 'src/verifier_study/cap8192.py', 'src/verifier_study/iid_pool.py',
           'src/verifier_study/bigcode_budget.py', 'src/verifier_study/bounded_session.py',
           'src/verifier_study/journal.py', 'src/verifier_study/generation.py', 'scripts/launch_bounded.py',
           'scripts/keep_awake.py', 'tests/test_cap8192.py', CFG['card'], CFG['parent_config'], CFG['fingerprint'],
           # Scoring and analysis are frozen before generation too.
           'scripts/cap8192_score.py', 'docker/cap8192/Dockerfile', '.github/workflows/cap8192-score.yml',
           'scripts/iid_pool_score.py', 'src/verifier_study/iid_pool_scoring.py', 'src/verifier_study/iid_evidence.py']
INHERITED = ('seed_namespace', 'model', 'model_path', 'fingerprint', 'dtype', 'sampling', 'packages')


def session_dir(k, root=ROOT):
    if type(k) is not int or not 1 <= k <= CFG['limits']['max_sessions']:
        raise ValueError('invalid_session')
    return Path(root) / 'runs' / ('%s-s%d' % (CFG['run_id'], k))


def c1_rows(root=ROOT):
    """The sealed c1 pool (parent index-0 cache, interrupted-run prefix, c1 calls), hash-checked."""
    run = Path(root) / CFG['c1']['run']
    for name, expected in CFG['c1']['sha256'].items():
        if sha(run / name) != expected:
            raise ValueError('c1_artifact_changed:' + name)
    return read(run / 'cached-pool.json') + read(run / 'prior-pool.json') + rows(run / 'generations.jsonl')


def task_ids(root=ROOT):
    return read(Path(root) / CFG['c1']['run'] / 'plan.json')['task_ids']


def _parent_checks(root=ROOT):
    parent_cfg = read(Path(root) / CFG['parent_config'])
    for key in INHERITED:
        if parent_cfg[key] != CFG[key]:
            raise ValueError('config_differs_from_parent:' + key)
    for name, expected in CFG['parent_sha256'].items():
        if sha(Path(root) / name) != expected:
            raise ValueError('parent_artifact_changed:' + name)


CALL_KEYS = ('task_id', 'arm', 'call_index', 'seed', 'max_new_tokens')
RECOVERY = 'recovery-01'


def closed_by(run):
    """How a session ended: its seal, a failure record, or an owner-reviewed interruption record; else None."""
    if (run / 'decision-freeze.json').exists():
        return 'decision-freeze.json'
    if (run / 'failure.json').exists():
        return 'failure.json'
    review = run / RECOVERY / 'recovery-review.json'
    if review.exists() and read(review).get('status') == 'reviewed_interrupted_partial_seal':
        seal = read(run / RECOVERY / 'interruption-seal.json')
        found = rows(run / 'generations.jsonl')
        if seal['rows'] != len(found) or seal['generations_sha256'] != (sha(run / 'generations.jsonl') if found else None):
            raise ValueError('interruption_seal_does_not_match_journal:' + run.name)
        return RECOVERY + '/recovery-review.json'
    return None


def started(run):
    """True once a session left any journal; a prepared session that never started is not counted."""
    return any((run / n).exists() for n in ('generations.jsonl', 'session-active.json', 'execution.lock',
                                            'failure.json', 'decision-freeze.json', RECOVERY))


def _earlier_sessions(k, ids, c1, root=ROOT):
    """Rows of sessions 1..k-1 in order, each closed and replayed; an unrecorded active call is charged once."""
    prefix, record = [], []
    for j in range(1, k):
        run = session_dir(j, root)
        closed = closed_by(run)
        if closed is None:
            raise ValueError('earlier_session_not_closed:s%d' % j)
        plan = read(run / 'plan.json')
        if plan['prefix_sha256'] != digest(prefix):
            raise ValueError('earlier_session_prefix_differs:s%d' % j)
        found = rows(run / 'generations.jsonl')
        validate_rows(CFG, ids, c1 + prefix, found)
        prefix = prefix + found
        lost = None
        if (run / 'active-call.json').exists():
            active = read(run / 'active-call.json')
            # Death between appending the row and removing active-call.json: the call is recorded, not lost.
            if not (found and all(found[-1].get(key) == active.get(key) for key in CALL_KEYS)):
                lost = lost_entry(CFG, ids, c1, prefix, active)
                prefix.append(lost)
        record.append({'session': j, 'plan_sha256': sha(run / 'plan.json'),
                       'generations_sha256': sha(run / 'generations.jsonl') if found else None, 'rows': len(found),
                       'closed_by': closed,
                       'lost_call': None if lost is None else {k2: lost[k2] for k2 in ('task_id', 'arm', 'call_index')}})
    return prefix, record


def propose_recovery(k, root=ROOT):
    """For a session that stopped with no closing record (power loss, sleep): write a proposal the owner reviews.

    Never restarts, never writes a seal. The owner checks that no worker is alive, then sets
    recovery-review.json status to `reviewed_interrupted_partial_seal` and fills reviewer and authorization.
    """
    run = session_dir(k, root)
    if closed_by(run) is not None or (run / RECOVERY).exists():
        raise ValueError('session_already_closed_or_proposed')
    if not started(run):
        raise ValueError('session_never_started')
    found = rows(run / 'generations.jsonl')
    observed = sorted(p.name for p in run.iterdir() if p.is_file())
    seal = {'session': k, 'rows': len(found), 'generations_sha256': sha(run / 'generations.jsonl') if found else None,
            'active_call': read(run / 'active-call.json') if (run / 'active-call.json').exists() else None,
            'observed_files': observed, 'proposed_utc': utc(),
            'rule': 'Recorded rows are kept; an unrecorded active call is charged at its cap and never reissued.'}
    (run / RECOVERY).mkdir()
    save(run / RECOVERY / 'interruption-seal.json', seal)
    review = {'status': 'proposed_pending_review', 'reviewer': None, 'user_authorization': None,
              'interruption_seal_sha256': sha(run / RECOVERY / 'interruption-seal.json'),
              'owner_checks': ['No python worker for this session is alive (Task Manager)',
                               'The host was not left generating after the interruption']}
    save(run / RECOVERY / 'recovery-review.json', review)
    return seal


def prepare(k, root=ROOT):
    root = Path(root)
    out = session_dir(k, root)
    if (out / 'plan.json').exists():
        raise ValueError('prepared_plan_exists_use_verify')
    _parent_checks(root)
    ids = task_ids(root)
    c1 = c1_rows(root)
    validate_prefix(CFG, ids, c1)
    parent_inputs = read(root / 'runs' / CFG['parent_run'] / 'inputs.json')
    inputs = []
    for arm in (REASONING, POOL):
        found = {i['task_id']: i for i in parent_inputs if i['arm'] == arm}
        if set(found) != set(ids):
            raise ValueError('parent_inputs_incomplete:' + arm)
        for tid in ids:
            item = found[tid]
            if digest(item['input_ids']) != item['input_ids_sha256']:
                raise ValueError('parent_input_hash:' + tid)
            if len(item['input_ids']) + CFG['limits']['reasoning_output'] > CFG['limits']['context_tokens']:
                raise ValueError('context_overflow:' + tid)
            inputs.append(item)
    prefix, earlier = _earlier_sessions(k, ids, c1, root)
    out.mkdir(parents=True, exist_ok=True)
    save(out / 'inputs.json', inputs)
    save(out / 'prefix.json', prefix)
    plan = {'schema_version': 1, 'run_id': out.name, 'session': k, 'config': CFG, 'task_ids': ids,
            'inputs_sha256': sha(out / 'inputs.json'), 'prefix_sha256': digest(prefix),
            'prefix_file_sha256': sha(out / 'prefix.json'), 'earlier_sessions': earlier,
            'first_new_call': next_call(CFG, ids, c1 + prefix, []),
            'expected_python': CFG['python'], 'expected_packages': CFG['packages'],
            'source_sha256': {s: sha(root / s) for s in SOURCES}, 'card_sha256_at_prepare': sha(root / CFG['card']),
            'protected_data_read': False, 'hidden_labels_read': False, 'prepared_utc': utc()}
    save(out / 'plan.json', plan)
    return plan


def verified(k, require_committed=False, root=ROOT):
    root = Path(root)
    out = session_dir(k, root)
    plan = read(out / 'plan.json')
    if plan['config'] != CFG or plan['session'] != k:
        raise ValueError('config_changed')
    for name, expected in plan['source_sha256'].items():
        if sha(root / name) != expected:
            raise ValueError('source_hash_mismatch:' + name)
    if sha(out / 'inputs.json') != plan['inputs_sha256'] or sha(out / 'prefix.json') != plan['prefix_file_sha256']:
        raise ValueError('frozen_inputs_changed')
    _parent_checks(root)
    ids = plan['task_ids']
    c1 = c1_rows(root)
    prefix, earlier = _earlier_sessions(k, ids, c1, root)
    if digest(prefix) != plan['prefix_sha256'] or earlier != plan['earlier_sessions']:
        raise ValueError('earlier_sessions_changed')
    if require_committed:
        names = list(plan['source_sha256']) + [rel(root, out / n) for n in ('plan.json', 'inputs.json', 'prefix.json',
                                                                           'method-review.json')]
        for name in names:
            raw = subprocess.check_output(['git', '-c', 'safe.directory=' + root.as_posix(), 'show', 'HEAD:' + name], cwd=root)
            if hashlib.sha256(raw).hexdigest() != sha(root / name):
                raise ValueError('freeze_not_committed:' + name)
        review = read(out / 'method-review.json')
        if review.get('generation_ready') is not True or review.get('plan_sha256') != sha(out / 'plan.json'):
            raise ValueError('method_review_not_ready')
    inputs = {(i['task_id'], i['arm']): i for i in read(out / 'inputs.json')}
    return plan, inputs, c1 + prefix


def runtime_matches(plan):
    import importlib.metadata
    found = {n: importlib.metadata.version(n) for n in plan['expected_packages']}
    if found != plan['expected_packages'] or platform.python_version() != plan['expected_python']:
        raise ValueError('runtime_differs_from_anchor:' + json.dumps({'python': platform.python_version(), **found}))


def free_gpu_mib():
    out = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], text=True)
    return int(out.splitlines()[0])


def arm_settings(arm):
    """Per-arm generate() settings (Amendment 2): thinking calls use a preallocated KV cache, which kept an
    8192-token decode at a flat 12 tok/s on the host where the growing cache fell to 2 tok/s; pool calls keep
    the c1 backend unchanged."""
    return dict(CFG['generation_by_arm'][arm])


def local_backend():
    """The c1 backend: load the fingerprinted checkpoint once; sample one call with its arm's settings."""
    import bigcode_budget as parent
    parent.fingerprints()
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from transformers import StoppingCriteria, StoppingCriteriaList
    from verifier_study.generation import LocalCausalLM
    model = LocalCausalLM(CFG['model_path'], CFG['model'])
    torch = model.torch

    class Stop(StoppingCriteria):
        def __init__(self, deadline):
            self.deadline = deadline

        def __call__(self, input_ids, scores, **kwargs):
            return self.deadline()

    def backend(call, inp, deadline):
        ids = torch.tensor([inp['input_ids']], device='cuda')
        mask = torch.ones_like(ids)
        torch.manual_seed(call['seed'])
        torch.cuda.manual_seed_all(call['seed'])
        torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            output = model.model.generate(input_ids=ids, attention_mask=mask, max_new_tokens=call['max_new_tokens'],
                                          stopping_criteria=StoppingCriteriaList([Stop(deadline)]),
                                          return_dict_in_generate=False, output_scores=False, output_logits=False,
                                          **CFG['sampling'], **arm_settings(call['arm']))
        torch.cuda.synchronize()
        output_ids = output[0, len(inp['input_ids']):].tolist()
        return {'output_ids': output_ids, 'raw_output': model.tokenizer.decode(output_ids, skip_special_tokens=False),
                'peak_vram_bytes': int(torch.cuda.max_memory_allocated())}
    return backend


PROBE_SEED, PROBE_SEGMENT = 20261022, 512


def probe_dir(root=ROOT):
    return Path(root) / 'runs' / (CFG['run_id'] + '-probe')


def local_probe_runner():
    """Load the checkpoint once; one forced-length thinking decode with per-segment time and memory."""
    import time
    import bigcode_budget as parent
    parent.fingerprints()
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from transformers import StoppingCriteria, StoppingCriteriaList
    from verifier_study.generation import LocalCausalLM
    model = LocalCausalLM(CFG['model_path'], CFG['model'])
    torch = model.torch

    def run(input_ids, tokens, wall_seconds):
        began, segments = time.monotonic(), []

        class Watch(StoppingCriteria):
            def __call__(self, ids, scores, **kwargs):
                made = ids.shape[1] - len(input_ids)
                if made % PROBE_SEGMENT == 0:
                    segments.append({'tokens': made, 'seconds': time.monotonic() - began,
                                     'allocated_peak_bytes': int(torch.cuda.max_memory_allocated()),
                                     'reserved_bytes': int(torch.cuda.memory_reserved())})
                return time.monotonic() - began >= wall_seconds
        ids = torch.tensor([input_ids], device='cuda')
        torch.manual_seed(PROBE_SEED)
        torch.cuda.manual_seed_all(PROBE_SEED)
        torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            output = model.model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=tokens,
                                          min_new_tokens=tokens, stopping_criteria=StoppingCriteriaList([Watch()]),
                                          **CFG['sampling'], **arm_settings(REASONING))
        torch.cuda.synchronize()
        return {'output_tokens': int(output.shape[1]) - len(input_ids), 'wall_seconds': time.monotonic() - began,
                'peak_vram_bytes': int(torch.cuda.max_memory_allocated()), 'segments': segments}
    return run


def probe(runner_factory=local_probe_runner, free_mib=free_gpu_mib, root=ROOT):
    """Owner-approved GPU probe before session 1: can this host decode 8192 thinking tokens without spilling?

    Uses the longest development input, forces the full 8192 tokens (EOS suppressed), keeps only time and
    memory per 512 tokens. The output text is discarded, never scored or reused. One run; no retry.
    """
    out = probe_dir(root)
    if (out / 'probe.json').exists() or (out / 'probe-started.json').exists():
        raise ValueError('probe_already_ran')
    limits = CFG['limits']
    free = free_mib()
    if free < limits['gpu_minimum_free_mib']:
        return {'status': 'deferred_insufficient_vram', 'free_mib': free}
    inputs = [i for i in read(Path(root) / 'runs' / CFG['parent_run'] / 'inputs.json') if i['arm'] == REASONING]
    longest = max(inputs, key=lambda i: (len(i['input_ids']), i['task_id']))
    out.mkdir(parents=True, exist_ok=True)
    save(out / 'probe-started.json', {'time_utc': utc(), 'free_mib': free, 'input_task': longest['task_id'],
                                      'input_tokens': len(longest['input_ids'])})
    result = runner_factory()(longest['input_ids'], limits['reasoning_output'], limits['soft_call_seconds'])
    rates = []
    for before, after in zip([{'tokens': 0, 'seconds': 0.0}] + result['segments'], result['segments']):
        rates.append((after['tokens'] - before['tokens']) / max(after['seconds'] - before['seconds'], 1e-9))
    report = dict(result, input_task=longest['task_id'], input_tokens=len(longest['input_ids']), free_mib_before=free,
                  free_mib_after=free_mib(), segment_tokens_per_second=rates,
                  mean_tokens_per_second=result['output_tokens'] / max(result['wall_seconds'], 1e-9),
                  output_text_kept=False, time_utc=utc())
    report['ready'] = (result['output_tokens'] == limits['reasoning_output']
                       and result['peak_vram_bytes'] <= limits['guard_peak_vram_bytes']
                       and min(rates, default=0) >= limits['guard_min_tokens_per_second'])
    save(out / 'probe.json', report)
    return report


def approve(k, by, root=ROOT, basis=None):
    """The owner's launch approval for session k; `basis` names the campaign approval it derives from."""
    out = session_dir(k, root)
    path = out / 'method-review.json'
    if path.exists():
        raise ValueError('method_review_exists')
    plan, _, _ = verified(k, False, root)
    review = {'plan_sha256': sha(out / 'plan.json'), 'generation_ready': True, 'reviewed_utc': utc(),
              'approved_by': by, 'session': k, 'basis': basis or 'direct owner approval of this session',
              'review_type': 'Owner launch approval of the experiment card; protocol critique is same-agent and '
                             'nonblind, not independent human peer review',
              'checks': {'task_ids': len(plan['task_ids']), 'first_new_call': plan['first_new_call'],
                         'earlier_sessions': len(plan['earlier_sessions'])},
              'scope': 'One BoundedSession within the card limits; no automatic retry; no paid compute.'}
    save(path, review)
    return review


def preflight(k, free_mib=free_gpu_mib, root=ROOT):
    """Every refusal generate would make before its session starts, without writing anything."""
    import bigcode_budget as parent
    out = session_dir(k, root)
    plan, _, _ = verified(k, False, root)
    report = {'run_id': plan['run_id'], 'session': k, 'first_new_call': plan['first_new_call']}
    try:
        verified(k, True, root)
        report['freeze'] = 'ok'
    except (ValueError, subprocess.CalledProcessError, OSError) as exc:
        report['freeze'] = type(exc).__name__ + ':' + str(exc)
    report['restart_guards'] = [n for n in ('execution.lock', 'session-active.json', 'active-call.json', 'failure.json',
                                            'generations.jsonl', 'sessions.jsonl', 'decision-freeze.json')
                                if (out / n).exists()]
    try:
        runtime_matches(plan)
        report['runtime'] = 'ok'
    except ValueError as exc:
        report['runtime'] = str(exc)
    try:
        parent.fingerprints()
        report['checkpoint'] = 'ok'
    except (ValueError, OSError) as exc:
        report['checkpoint'] = type(exc).__name__ + ':' + str(exc)
    report['free_mib'] = free_mib()
    report['guard_mib'] = CFG['limits']['gpu_minimum_free_mib']
    review = out / 'method-review.json'
    report['method_review_ready'] = review.exists() and read(review).get('generation_ready') is True
    found = probe_dir(root) / 'probe.json'
    report['probe_ready'] = found.exists() and read(found).get('ready') is True
    report['ready'] = (report['runtime'] == 'ok' and report['checkpoint'] == 'ok' and report['freeze'] == 'ok'
                       and report['probe_ready']
                       and report['method_review_ready'] and not report['restart_guards']
                       and report['free_mib'] >= report['guard_mib'] and plan['first_new_call'] is not None)
    return report


def resource_guard(row):
    """True when a call shows the memory spill seen in October17: allocator peak or decode rate."""
    limits = CFG['limits']
    slow = (row['output_tokens'] >= limits['guard_min_tokens']
            and row['output_tokens'] / max(row['wall_seconds'], 1e-9) < limits['guard_min_tokens_per_second'])
    return row['peak_vram_bytes'] > limits['guard_peak_vram_bytes'] or slow


def generate(k, backend_factory=local_backend, free_mib=free_gpu_mib, require_committed=True, root=ROOT,
             exit=os._exit):
    from verifier_study.bigcode_budget import extract_and_gate
    out = session_dir(k, root)
    try:
        plan, inputs, prefix = verified(k, require_committed, root)
        runtime_matches(plan)
    except (ValueError, subprocess.CalledProcessError) as exc:
        # Refused before any session journal: exit 0 so the launcher does not record a failure and the
        # session number stays usable once the cause is fixed.
        append(out / 'refusals.jsonl', {'time_utc': utc(), 'pid': os.getpid(), 'error': type(exc).__name__ + ':' + str(exc)})
        print('REFUSED before start: %s' % exc, flush=True)
        return 'refused_before_start'
    limits = CFG['limits']
    free = free_mib()
    append(out / 'resource-checks.jsonl', {'time_utc': utc(), 'pid': os.getpid(), 'free_mib': free,
                                           'guard_mib': limits['gpu_minimum_free_mib']})
    if free < limits['gpu_minimum_free_mib']:
        save(out / 'progress.json', {'status': 'deferred_insufficient_vram', 'free_mib': free, 'model_calls': 0})
        return 'deferred_insufficient_vram'
    session = BoundedSession(out, limits['session_seconds'], limits['closing_reserve_seconds'], limits['soft_call_seconds'],
                             limits['call_hard_grace_seconds'], git(root, 'rev-parse', 'HEAD'),
                             heartbeat_seconds=limits['heartbeat_seconds'], exit=exit).start()
    ids = plan['task_ids']
    eos = set(CFG['sampling']['eos_token_id'])
    try:
        backend = backend_factory()
        status = 'schedule_complete'
        while True:
            call = next_call(CFG, ids, prefix, session.records)
            if call is None:
                break
            # A call never starts without room for its full soft wall, so session end cannot truncate it.
            if session.remaining() - limits['closing_reserve_seconds'] < limits['soft_call_seconds']:
                status = 'time_budget_exhausted'
                break
            inp = inputs[(call['task_id'], call['arm'])]

            def run(deadline, call=call, inp=inp):
                fields = backend(call, inp, deadline)
                output_ids = fields['output_ids']
                if not 1 <= len(output_ids) <= call['max_new_tokens']:
                    raise ValueError('unexpected_output_length')
                return dict(fields, model=CFG['model'], output_tokens=len(output_ids),
                            cap_hit=len(output_ids) == call['max_new_tokens'], eos_seen=output_ids[-1] in eos,
                            selection=extract_and_gate(fields['raw_output'], call['arm'], inp['prelude'], inp['entry_point']))
            record = session.call(call, len(inp['input_ids']), inp['input_ids_sha256'], run)
            record['resource_limited'] = bool(record['soft_time_limit_reached'] or resource_guard(record))
            session.record(record, validate=lambda new: validate_rows(CFG, ids, prefix, new))
            print('%d %s %s %d tokens=%d %.0fs' % (len(session.records), call['task_id'], call['arm'], call['call_index'],
                                                   record['output_tokens'], record['wall_seconds']), flush=True)
            if resource_guard(record):
                status = 'resource_guard_stop'
                break
        chosen = decisions(CFG, ids, prefix, session.records)
        save(out / 'selected-decisions.json', chosen)
        save(out / 'pool-manifest.json', pool_manifest(ids, prefix, session.records))
        seal = {'plan_sha256': sha(out / 'plan.json'), 'prefix_sha256': plan['prefix_sha256'],
                'decisions_sha256': sha(out / 'selected-decisions.json'),
                'pool_manifest_sha256': sha(out / 'pool-manifest.json'),
                'schedule_complete': next_call(CFG, ids, prefix, session.records) is None,
                'hidden_labels_read': False}
    except BaseException as exc:
        session.fail(exc)
        raise
    return session.close(status, seal)['status']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('operation', choices=['probe', 'prepare', 'verify', 'approve', 'preflight', 'generate',
                                              'propose-recovery'])
    parser.add_argument('--session', type=int)
    parser.add_argument('--uncommitted', action='store_true', help='verify only: skip HEAD checks and method review')
    parser.add_argument('--by', help='approve only: who approves the launch')
    args = parser.parse_args()
    if args.operation == 'probe':
        report = probe()
        print(json.dumps({k: report.get(k) for k in ('status', 'ready', 'output_tokens', 'wall_seconds',
                                                      'mean_tokens_per_second', 'peak_vram_bytes', 'free_mib_after')
                          if k in report}, indent=2))
        return
    if args.session is None:
        parser.error('--session is required')
    if args.operation == 'prepare':
        plan = prepare(args.session)
        print(json.dumps({k: plan[k] for k in ('run_id', 'session', 'earlier_sessions', 'first_new_call')}, indent=2))
    elif args.operation == 'verify':
        plan, inputs, prefix = verified(args.session, require_committed=not args.uncommitted)
        print(json.dumps({'run_id': plan['run_id'], 'tasks': len(plan['task_ids']), 'prefix_rows': len(prefix),
                          'first_new_call': plan['first_new_call']}))
    elif args.operation == 'approve':
        if not args.by:
            parser.error('approve needs --by')
        print(json.dumps(approve(args.session, args.by), indent=2))
    elif args.operation == 'preflight':
        report = preflight(args.session)
        print(json.dumps(report, indent=2))
        raise SystemExit(0 if report['ready'] else 1)
    elif args.operation == 'propose-recovery':
        print(json.dumps(propose_recovery(args.session), indent=2))
    else:
        print(json.dumps({'status': generate(args.session)}))


if __name__ == '__main__':
    main()
