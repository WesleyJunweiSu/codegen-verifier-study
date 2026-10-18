#!/usr/bin/env python3
"""Budget-matched iid pool on BigCodeBench development48.

--config selects the frozen config (default configs/iid-pool-development.json,
the October18 run). A continuation config names a prior interrupted run of the
same schedule; its saved rows are reused as a hash-bound prefix (prior-pool.json)
and the new run makes only the calls that remain. The prior run itself is never
restarted and its journals are never modified.

prepare   Pure JSON: reuse the parent's hash-checked iid inputs and its index-0
          samples (plus any prior run's rows), freeze plan.json / inputs.json /
          cached-pool.json (/ prior-pool.json). No model.
verify    Check sources, config, inputs and cache against the frozen plan.
approve   The owner records launch approval: writes method-review.json bound to
          the current plan hash. Commit it before generate.
preflight Windows host, read-only, about a minute: verify plus Python/package
          versions, checkpoint fingerprint and free GPU memory. No model load,
          no session, no journal writes.
generate  Windows host only: one BoundedSession, round-major sampling until each
          task spends 4096 output tokens or 32 calls, then freeze decisions for
          the three prespecified selectors and the pool manifest. No retries,
          no candidate execution, no hidden data.

Launch through scripts/keep_awake.py and scripts/launch_bounded.py so the host
does not sleep mid-session and a crash leaves a failure record.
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
from verifier_study.iid_pool import ARM, decisions, next_call, pool_manifest, validate_cached, validate_rows  # noqa: E402
from verifier_study.journal import append, git, read, rel, rows, save, sha, utc  # noqa: E402

DEFAULT_CONFIG = 'configs/iid-pool-development.json'
BASE_SOURCES = ['scripts/iid_pool.py', 'src/verifier_study/iid_pool.py', 'src/verifier_study/bigcode_budget.py',
                'src/verifier_study/bounded_session.py', 'src/verifier_study/journal.py',
                'src/verifier_study/generation.py', 'scripts/launch_bounded.py', 'scripts/keep_awake.py',
                'tests/test_iid_pool.py']
INHERITED = ('seed_namespace', 'model', 'model_path', 'fingerprint', 'dtype', 'sampling', 'packages')


def configure(config=DEFAULT_CONFIG, root=ROOT):
    """Select the frozen config; every operation below reads these module globals."""
    global CONFIG, CFG, OUT, PARENT, SOURCES
    CONFIG = Path(config).as_posix()
    CFG = read(root / CONFIG)
    OUT = root / 'runs' / CFG['run_id']
    PARENT = root / 'runs' / CFG['parent_run']
    SOURCES = [CONFIG] + BASE_SOURCES + [CFG['parent_config'], CFG['fingerprint']]
    return CFG


configure()


def _parent_checks(root=ROOT):
    parent_cfg = read(root / CFG['parent_config'])
    for key in INHERITED:
        if parent_cfg[key] != CFG[key]:
            raise ValueError('config_differs_from_parent:' + key)
    for name, key in (('plan.json', 'parent_plan_sha256'), ('inputs.json', 'parent_inputs_sha256'),
                      ('generations.jsonl', 'parent_generations_sha256')):
        if sha(root / 'runs' / CFG['parent_run'] / name) != CFG[key]:
            raise ValueError('parent_artifact_changed:' + name)
    if sha(root / CFG['parent_config']) != CFG['parent_config_sha256']:
        raise ValueError('parent_config_changed')
    if sha(root / CFG['anchor_matrix']) != CFG['anchor_matrix_sha256']:
        raise ValueError('anchor_matrix_changed')
    return read(root / 'runs' / CFG['parent_run'] / 'plan.json')


def _prior_run_checks(root):
    """The interrupted earlier run this config continues: hashes fixed, never sealed, never restarted."""
    spec = CFG['prior_run']
    run = root / 'runs' / spec['run_id']
    for name, key in (('plan.json', 'plan_sha256'), ('generations.jsonl', 'generations_sha256'),
                      ('failure.json', 'failure_sha256')):
        if sha(run / name) != spec[key]:
            raise ValueError('prior_artifact_changed:' + name)
    if (run / 'decision-freeze.json').exists():
        raise ValueError('prior_run_is_sealed_not_interrupted')
    return read(run / 'plan.json'), rows(run / 'generations.jsonl')


def prior_rows(out):
    """Validated prefix rows frozen at prepare, or [] for a run without a prior run."""
    path = Path(out) / 'prior-pool.json'
    return read(path) if path.exists() else []


def prepare(root=ROOT, out=None):
    out = out or OUT
    if (out / 'plan.json').exists():
        raise ValueError('prepared_plan_exists_use_verify')
    parent_plan = _parent_checks(root)
    ids = parent_plan['task_ids']
    parent_inputs = read(root / 'runs' / CFG['parent_run'] / 'inputs.json')
    inputs = [i for i in parent_inputs if i['arm'] == ARM]
    by_task = {i['task_id']: i for i in inputs}
    if len(inputs) != len(ids) or set(by_task) != set(ids):
        raise ValueError('parent_iid_inputs_incomplete')
    for item in inputs:
        if digest(item['input_ids']) != item['input_ids_sha256']:
            raise ValueError('parent_input_hash:' + item['task_id'])
        if len(item['input_ids']) + CFG['limits']['output_per_task'] > CFG['limits']['context_tokens']:
            raise ValueError('context_overflow:' + item['task_id'])
    inputs = [by_task[t] for t in ids]
    cached = [r for r in rows(root / 'runs' / CFG['parent_run'] / 'generations.jsonl') if r['arm'] == ARM]
    for row in cached:
        if row['input_ids_sha256'] != by_task[row['task_id']]['input_ids_sha256'] or row['model'] != CFG['model']:
            raise ValueError('cached_input_or_model:' + row['task_id'])
    validate_cached(CFG, ids, cached)
    out.mkdir(parents=True, exist_ok=True)
    save(out / 'inputs.json', inputs)
    save(out / 'cached-pool.json', cached)
    prior = []
    if CFG.get('prior_run'):
        prior_plan, prior = _prior_run_checks(root)
        if prior_plan['task_ids'] != ids or prior_plan['cached_sha256'] != sha(out / 'cached-pool.json'):
            raise ValueError('prior_run_schedule_differs')
        if sha(root / prior_plan['config']['card']) != prior_plan['card_sha256_at_prepare']:
            raise ValueError('prior_card_changed')
        validate_rows(CFG, ids, cached, prior)  # the saved rows are exactly this schedule's first calls
        save(out / 'prior-pool.json', prior)
    plan = {'schema_version': 1, 'run_id': CFG['run_id'], 'config': CFG, 'task_ids': ids,
            'inputs_sha256': sha(out / 'inputs.json'), 'cached_sha256': sha(out / 'cached-pool.json'),
            'cached_samples': len(cached), 'cached_output_tokens': sum(r['output_tokens'] for r in cached),
            'prior_run': CFG.get('prior_run', {}).get('run_id'),
            'prior_sha256': sha(out / 'prior-pool.json') if prior else None,
            'prior_samples': len(prior), 'prior_output_tokens': sum(r['output_tokens'] for r in prior),
            'expected_python': CFG['python'], 'expected_packages': CFG['packages'],
            'source_sha256': {s: sha(root / s) for s in SOURCES},
            'first_new_call': next_call(CFG, ids, cached, prior), 'generation_calls': 0,
            'card_sha256_at_prepare': sha(root / CFG['card']),
            'scoring_release_sha256_at_prepare': sha(root / 'configs' / 'iid-pool-scoring-release.json'),
            'protected_data_read': False, 'prepared_utc': utc()}
    save(out / 'plan.json', plan)
    return plan


def verified(require_committed=False, root=ROOT, out=None):
    out = out or OUT
    plan = read(out / 'plan.json')
    if plan['config'] != CFG:
        raise ValueError('config_changed')
    for name, expected in plan['source_sha256'].items():
        if sha(root / name) != expected:
            raise ValueError('source_hash_mismatch:' + name)
    if sha(out / 'inputs.json') != plan['inputs_sha256'] or sha(out / 'cached-pool.json') != plan['cached_sha256']:
        raise ValueError('frozen_inputs_changed')
    _parent_checks(root)
    inputs, cached = read(out / 'inputs.json'), read(out / 'cached-pool.json')
    validate_cached(CFG, plan['task_ids'], cached)
    frozen = ['plan.json', 'inputs.json', 'cached-pool.json', 'method-review.json']
    if plan.get('prior_run'):
        if sha(out / 'prior-pool.json') != plan['prior_sha256']:
            raise ValueError('frozen_prior_changed')
        _prior_run_checks(root)
        validate_rows(CFG, plan['task_ids'], cached, prior_rows(out))
        frozen.append('prior-pool.json')
    if require_committed:
        names = list(plan['source_sha256']) + [rel(root, out / n) for n in frozen]
        for name in names:
            raw = subprocess.check_output(['git', '-c', 'safe.directory=' + root.as_posix(), 'show', 'HEAD:' + name], cwd=root)
            if hashlib.sha256(raw).hexdigest() != sha(root / name):
                raise ValueError('freeze_not_committed:' + name)
        review = read(out / 'method-review.json')
        if review.get('generation_ready') is not True or review.get('plan_sha256') != sha(out / 'plan.json'):
            raise ValueError('method_review_not_ready')
    return plan, inputs, cached


def runtime_matches(plan):
    import importlib.metadata
    found = {n: importlib.metadata.version(n) for n in plan['expected_packages']}
    if found != plan['expected_packages'] or platform.python_version() != plan['expected_python']:
        raise ValueError('runtime_differs_from_anchor:' + json.dumps({'python': platform.python_version(), **found}))


def free_gpu_mib():
    out = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], text=True)
    return int(out.splitlines()[0])


def local_backend():
    """Load the fingerprinted local checkpoint once; return backend(call, inp, deadline) -> fields."""
    import bigcode_budget as parent  # fingerprint check against configs/model-fingerprint.json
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
                                          **CFG['sampling'])
        torch.cuda.synchronize()
        output_ids = output[0, len(inp['input_ids']):].tolist()
        return {'output_ids': output_ids, 'raw_output': model.tokenizer.decode(output_ids, skip_special_tokens=False),
                'peak_vram_bytes': int(torch.cuda.max_memory_allocated())}
    return backend


def approve(by, root=ROOT, out=None):
    """Owner-run approval record; generate refuses without it committed at HEAD."""
    out = out or OUT
    path = out / 'method-review.json'
    if path.exists():
        raise ValueError('method_review_exists')
    plan, _, cached = verified(False, root, out)
    review = {'plan_sha256': sha(out / 'plan.json'), 'generation_ready': True, 'reviewed_utc': utc(),
              'approved_by': by, 'review_type': 'Owner launch approval of the experiment card; protocol critique is '
              'same-agent and nonblind, not independent human peer review',
              'checks': {'task_ids': len(plan['task_ids']), 'cached_index0_samples': len(cached),
                         'prior_run': plan.get('prior_run'), 'prior_samples': plan.get('prior_samples', 0),
                         'first_new_call': plan['first_new_call'],
                         'scoring_release_sha256_at_prepare': plan['scoring_release_sha256_at_prepare']},
              'scope': 'One BoundedSession within the card limits; no automatic retry; no paid compute.'}
    save(path, review)
    return review


def preflight(free_mib=free_gpu_mib, root=ROOT, out=None):
    """Everything generate checks before its session, without writing anything."""
    import bigcode_budget as parent
    out = out or OUT
    plan, inputs, cached = verified(False, root, out)
    report = {'run_id': plan['run_id'], 'tasks': len(plan['task_ids']), 'cached_samples': len(cached),
              'prior_samples': plan.get('prior_samples', 0), 'first_new_call': plan['first_new_call']}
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
    report['ready'] = report['runtime'] == 'ok' and report['checkpoint'] == 'ok' and report['free_mib'] >= report['guard_mib']
    return report


def generate(backend_factory=local_backend, free_mib=free_gpu_mib, require_committed=True, root=ROOT, out=None,
             exit=os._exit):
    from verifier_study.bigcode_budget import extract_and_gate
    out = out or OUT
    plan, inputs, cached = verified(require_committed, root, out)
    prior = prior_rows(out)  # frozen rows of the interrupted prior run, charged to the same budgets
    runtime_matches(plan)
    free = free_mib()
    append(out / 'resource-checks.jsonl', {'time_utc': utc(), 'pid': os.getpid(), 'free_mib': free,
                                           'guard_mib': CFG['limits']['gpu_minimum_free_mib']})
    if free < CFG['limits']['gpu_minimum_free_mib']:
        save(out / 'progress.json', {'status': 'deferred_insufficient_vram', 'free_mib': free, 'model_calls': 0})
        return 'deferred_insufficient_vram'
    limits = CFG['limits']
    session = BoundedSession(out, limits['session_seconds'], limits['closing_reserve_seconds'], limits['soft_call_seconds'],
                             limits['call_hard_grace_seconds'], git(root, 'rev-parse', 'HEAD'),
                             heartbeat_seconds=limits['heartbeat_seconds'], exit=exit).start()
    ids = plan['task_ids']
    by_task = {i['task_id']: i for i in inputs}
    eos = set(CFG['sampling']['eos_token_id'])
    try:
        backend = backend_factory()
        status = 'complete'
        while True:
            call = next_call(CFG, ids, cached, prior + session.records)
            if call is None:
                break
            if session.should_stop():
                status = 'time_budget_exhausted'
                break
            inp = by_task[call['task_id']]

            def run(deadline, call=call, inp=inp):
                fields = backend(call, inp, deadline)
                output_ids = fields['output_ids']
                if not 1 <= len(output_ids) <= call['max_new_tokens']:
                    raise ValueError('unexpected_output_length')
                return dict(fields, model=CFG['model'], output_tokens=len(output_ids),
                            cap_hit=len(output_ids) == call['max_new_tokens'], eos_seen=output_ids[-1] in eos,
                            selection=extract_and_gate(fields['raw_output'], ARM, inp['prelude'], inp['entry_point']))
            record = session.call(call, len(inp['input_ids']), inp['input_ids_sha256'], run)
            session.record(record, validate=lambda new: validate_rows(CFG, ids, cached, prior + new))
            print('%d %s %d tokens=%d' % (len(session.records), call['task_id'], call['call_index'], record['output_tokens']), flush=True)
        everything = prior + session.records
        chosen = decisions(CFG, ids, cached, everything)
        save(out / 'selected-decisions.json', chosen)
        save(out / 'pool-manifest.json', pool_manifest(CFG, ids, cached, everything))
        seal = {'plan_sha256': sha(out / 'plan.json'), 'cached_sha256': plan['cached_sha256'],
                'prior_sha256': plan.get('prior_sha256'), 'prior_calls': len(prior),
                'decisions_sha256': sha(out / 'selected-decisions.json'), 'pool_manifest_sha256': sha(out / 'pool-manifest.json'),
                'complete_pools': sum(1 for d in chosen if d['selector'] == 's2_ast_cluster' and d['pool_complete']),
                'remaining_calls_exist': next_call(CFG, ids, cached, everything) is not None,
                'hidden_labels_read': False}
    except BaseException as exc:
        session.fail(exc)
        raise
    return session.close(status, seal)['status']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('operation', choices=['prepare', 'verify', 'approve', 'preflight', 'generate'])
    parser.add_argument('--config', default=DEFAULT_CONFIG, help='frozen run config (repository-relative path)')
    parser.add_argument('--uncommitted', action='store_true', help='verify only: skip HEAD checks and method review')
    parser.add_argument('--by', help='approve only: who approves the launch')
    args = parser.parse_args()
    configure(args.config)
    if args.operation == 'prepare':
        plan = prepare()
        print(json.dumps({k: plan[k] for k in ('run_id', 'cached_samples', 'cached_output_tokens', 'prior_run',
                                               'prior_samples', 'prior_output_tokens', 'first_new_call')}, indent=2))
    elif args.operation == 'verify':
        plan, inputs, cached = verified(require_committed=not args.uncommitted)
        print(json.dumps({'run_id': plan['run_id'], 'tasks': len(plan['task_ids']), 'inputs': len(inputs),
                          'cached_samples': len(cached), 'prior_samples': plan.get('prior_samples', 0)}))
    elif args.operation == 'approve':
        if not args.by:
            parser.error('approve needs --by')
        print(json.dumps(approve(args.by), indent=2))
    elif args.operation == 'preflight':
        report = preflight()
        print(json.dumps(report, indent=2))
        raise SystemExit(0 if report['ready'] else 1)
    else:
        print(json.dumps({'status': generate()}))


if __name__ == '__main__':
    main()
