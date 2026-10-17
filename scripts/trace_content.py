"""Frozen exact-token trace-content controls. No hidden data or task execution."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import bigcode_budget as base
from verifier_study.answer_budget import answer_seed
from verifier_study.bigcode_budget import digest, extract_and_gate
from verifier_study.trace_content import ARMS, NEW_ARMS, split_prefix, control_ids, schedule, validate_rows, decisions

RUN_ID = 'bigcode-trace-content-20261017'
OUT = ROOT / 'runs' / RUN_ID
PARENT = ROOT / 'runs/bigcode-answer-budget-20261015'
CONFIG = ROOT / 'configs/trace-content-development.json'
sha, save, append, rows = base.sha, base.save, base.append, base.rows


def read(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def utc(): return datetime.now(timezone.utc).isoformat()
def rel(path): return Path(path).relative_to(ROOT).as_posix()


def configuration():
    cfg = read(CONFIG)
    required = {'run_id': RUN_ID, 'parent_run': PARENT.name, 'arms': list(ARMS),
        'new_arms': list(NEW_ARMS), 'answer_cap': 1024, 'filler_text': '.', 'cumulative_session_seconds': 14400,
        'soft_call_seconds': 300, 'hard_grace_seconds': 15, 'closing_reserve_seconds': 30, 'gpu_minimum_free_mib': 9216,
        'paid_gpu_api_spend': 0, 'automatic_retries': 0}
    if any(cfg.get(k) != v for k, v in required.items()):
        raise ValueError('fixed_configuration_changed')
    return cfg


def check_bindings(bindings, committed=False):
    for name, expected in bindings.items():
        if sha(ROOT / name) != expected: raise ValueError('changed:' + name)
        if committed:
            raw = subprocess.check_output(['git', '-c', 'safe.directory=' + ROOT.as_posix(), 'show', 'HEAD:' + name], cwd=ROOT)
            if hashlib.sha256(raw).hexdigest() != expected: raise ValueError('not_committed:' + name)


def build_records(parent_plan, parent_inputs, generation, selected, token_info, decode=None, existing=None):
    """Exact IDs only; decode is used once in prepare, never to reconstruct IDs."""
    prefix_rows = {r['task_id']: r for r in generation if r['stage'] == 'reserved_reason'}
    answer_rows = {r['task_id']: r for r in generation if r['stage'] == 'reserved_answer'}
    choices = {d['task_id']: d for d in selected if d['arm'] == 'reserved'}
    ids = parent_plan['task_ids']
    if (len(ids) != 48 or len(set(ids)) != 48 or set(prefix_rows) != set(ids)
            or len(answer_rows) != 47 or set(ids) - set(answer_rows) != {'BigCodeBench/509'}):
        raise ValueError('parent_cohort_or_missing_answer_changed')
    inputs, anchors, audit = [], [], []
    for tid in ids:
        inp = parent_inputs[tid, 'reasoning']
        first = prefix_rows[tid]
        parts = split_prefix(inp['input_ids'], first['output_ids'], token_info['opening_ids'],
            parent_plan['close_id'], parent_plan['forced_suffix'], parent_plan['newlines'], parent_plan['sampling']['eos_token_id'])
        anchor_ids = parts['anchor_input_ids']
        answer = answer_rows.get(tid)
        old = choices[tid]
        if answer:
            expected_adaptation = {'injected_ids': parent_plan['newlines'] if parts['closure'] == 'natural' else parent_plan['forced_suffix'],
                                   'removed_terminal_eos_ids': parts['removed_terminal_eos_ids']}
            if (answer['input_ids_sha256'] != digest(anchor_ids) or answer['input_tokens'] != len(anchor_ids)
                    or answer['seed'] != answer_seed(tid) or answer['max_new_tokens'] != 1024
                    or answer['model'] != base.CFG['model'] or answer['input_adaptation'] != expected_adaptation):
                raise ValueError('saved_answer_input_or_sampling_changed:' + tid)
        else:
            lost = read(PARENT / 'active-call.json')
            if (lost['task_id'] != tid or lost['input_ids_sha256'] != digest(anchor_ids)
                    or lost['input_tokens'] != len(anchor_ids) or old['generation_complete'] or old['code'] is not None):
                raise ValueError('lost_anchor_changed')
        common = {'task_id': tid, 'entry_point': inp['entry_point'], 'prelude': inp['prelude'],
            'body_tokens': len(parts['body_ids']), 'source_body_sha256': digest(parts['body_ids']),
            'opening_ids': parts['opening_ids'], 'closing_ids': parts['closing_ids'],
            'removed_terminal_eos_ids': parts['removed_terminal_eos_ids'], 'closure': parts['closure'],
            'anchor_input_ids_sha256': digest(anchor_ids), 'source_prefix_output_tokens': first['output_tokens']}
        anchor_input = dict(common, arm='saved_prefix', input_ids=anchor_ids,
                            input_ids_sha256=digest(anchor_ids), input_tokens=len(anchor_ids))
        anchor_choice = dict(old, arm='saved_prefix', source='parent_cache' if answer else 'parent_missing')
        if decode and answer:
            prefix_text = decode(anchor_ids[len(inp['input_ids']):])
            if extract_and_gate(prefix_text + answer['raw_output'], 'reasoning', inp['prelude'], inp['entry_point']) != old['selection']:
                raise ValueError('anchor_selection_replay:' + tid)
        anchors.append({'task_id': tid, 'input': anchor_input, 'decision': anchor_choice,
                        'parent_answer_present': answer is not None, 'parent_answer_soft_stop': answer['soft_time_limit_reached'] if answer else None})
        lengths = {}
        for arm in NEW_ARMS:
            current = control_ids(parts, arm, token_info['filler_id'])
            if arm == 'filler' and len(current) != len(anchor_ids): raise ValueError('filler_length_changed')
            if arm == 'empty' and len(current) != len(anchor_ids) - len(parts['body_ids']): raise ValueError('empty_not_exact_deletion')
            suffix_ids = current[len(inp['input_ids']):]
            prefix_text = decode(suffix_ids) if decode else existing[tid, arm]['selection_prefix']
            record = dict(common, arm=arm, input_ids=current, input_ids_sha256=digest(current), input_tokens=len(current),
                          selection_prefix=prefix_text, selection_prefix_ids_sha256=digest(suffix_ids))
            inputs.append(record); lengths[arm] = len(current)
        audit.append({'task_id': tid, 'body_tokens': len(parts['body_ids']), 'closure': parts['closure'],
                      'anchor_input_tokens': len(anchor_ids), 'control_input_tokens': lengths,
                      'anchor_answer_input_hash_verified': answer is not None, 'lost_input_hash_verified': answer is None})
    return inputs, anchors, audit


def prepare():
    if (OUT / 'plan.json').exists() or (OUT / 'inputs.json').exists(): raise ValueError('preparation_already_exists')
    cfg = configuration(); tick = time.monotonic()
    from answer_budget_recovery import audit_seal as audit_parent
    parent = audit_parent(require_committed=True)
    base_plan, _ = base.verified(require_committed=True)
    base.fingerprints()
    os.environ['HF_HUB_OFFLINE'] = '1'; os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(base.CFG['model_path'], local_files_only=True)
    opening = tokenizer.encode('<think>\n', add_special_tokens=False)
    filler = tokenizer.encode('.', add_special_tokens=False)
    if (len(opening) != 2 or tokenizer.decode(opening, skip_special_tokens=False) != '<think>\n'
            or len(filler) != 1 or tokenizer.decode(filler, skip_special_tokens=False) != '.'
            or filler[0] in set(tokenizer.all_special_ids) | set(parent['plan']['sampling']['eos_token_id']) | {opening[0], parent['plan']['close_id']}):
        raise ValueError('token_boundary_or_filler_verification')
    token_info = {'opening_ids': opening, 'opening_location': 'generated_prefix_start', 'filler_id': filler[0],
                  'filler_text': '.', 'filler_non_special_verified': True, 'no_input_retokenization': True}
    decode = lambda values: tokenizer.decode(values, skip_special_tokens=False)
    inputs, anchors, lengths = build_records(parent['plan'], parent['inputs'], rows(PARENT / 'combined-generations.jsonl'),
        parent['decisions'], token_info, decode=decode)
    if len(inputs) != 96 or any(len(i['input_ids']) + 1024 > parent['plan']['context_tokens'] for i in inputs):
        raise ValueError('input_count_or_context_overflow')
    sources = ['configs/trace-content-development.json', 'scripts/trace_content.py', 'src/verifier_study/trace_content.py',
        'tests/test_trace_content.py', 'runs/' + RUN_ID + '/experiment-card.md', 'scripts/answer_budget_recovery.py',
        'src/verifier_study/answer_budget.py'] + list(base_plan['source_sha256'])
    parent_bindings = {**parent['bindings'], **parent['plan']['source_sha256'], **parent['plan']['parent_bindings'],
                       rel(base.OUT / 'inputs.json'): sha(base.OUT / 'inputs.json')}
    OUT.mkdir(parents=True, exist_ok=True)
    save(OUT / 'inputs.json', inputs); save(OUT / 'cached-anchors.json', anchors)
    plan = {'config': cfg, 'model': base.CFG['model'], 'task_ids': parent['plan']['task_ids'], 'schedule': schedule(parent['plan']['task_ids']),
        'sampling': parent['plan']['sampling'], 'context_tokens': parent['plan']['context_tokens'], 'token_info': token_info,
        'max_new_output_tokens': 98304, 'source_sha256': {name: sha(ROOT / name) for name in sources},
        'parent_bindings': parent_bindings, 'inputs_sha256': sha(OUT / 'inputs.json'), 'anchors_sha256': sha(OUT / 'cached-anchors.json'),
        'python': platform.python_version(), 'packages': base.packages(), 'length_audit': lengths,
        'preparation_seconds': time.monotonic() - tick, 'hidden_labels_read': False, 'model_calls': 0,
        'cached_anchor_count': 48, 'cached_answer_count': 47, 'missing_anchor_task_id': 'BigCodeBench/509'}
    save(OUT / 'plan.json', plan)
    print(json.dumps({'prepared_inputs': 96, 'anchors': 48, 'cached_answers': 47, 'new_calls_max': 96,
                      'new_output_tokens_max': 98304, 'filler_id': filler[0], 'preparation_seconds': plan['preparation_seconds']}), flush=True)


def verified(require_committed=False, check_runtime=True):
    plan = read(OUT / 'plan.json')
    if plan['config'] != configuration(): raise ValueError('config_changed')
    if check_runtime and (plan['python'] != platform.python_version() or plan['packages'] != base.packages()):
        raise ValueError('generation_runtime_changed')
    bindings = {**plan['source_sha256'], **plan['parent_bindings'], rel(OUT / 'inputs.json'): plan['inputs_sha256'],
                rel(OUT / 'cached-anchors.json'): plan['anchors_sha256'], rel(OUT / 'plan.json'): sha(OUT / 'plan.json')}
    check_bindings(bindings, require_committed)
    inputs_list = read(OUT / 'inputs.json'); anchors = read(OUT / 'cached-anchors.json')
    controls = {(i['task_id'], i['arm']): i for i in inputs_list}
    if len(inputs_list) != 96 or len(controls) != 96 or plan['schedule'] != schedule(plan['task_ids']):
        raise ValueError('schedule_or_input_keys')
    parent_inputs = {(i['task_id'], i['arm']): i for i in read(base.OUT / 'inputs.json')}
    reconstructed, expected_anchors, lengths = build_records(read(PARENT / 'plan.json'), parent_inputs,
        rows(PARENT / 'combined-generations.jsonl'), read(PARENT / 'selected-decisions.json'), plan['token_info'], existing=controls)
    if inputs_list != reconstructed or anchors != expected_anchors or lengths != plan['length_audit']:
        raise ValueError('frozen_input_reconstruction_changed')
    if plan['max_new_output_tokens'] != 98304 or plan['sampling'] != read(PARENT / 'plan.json')['sampling']:
        raise ValueError('sampling_or_budget_changed')
    if require_committed:
        review = read(OUT / 'method-review.json')
        if review['plan_sha256'] != sha(OUT / 'plan.json') or review['generation_ready'] is not True:
            raise ValueError('method_review_required')
        check_bindings({rel(OUT / 'method-review.json'): sha(OUT / 'method-review.json')}, True)
    inputs = dict(controls)
    inputs.update({(a['task_id'], 'saved_prefix'): a['input'] for a in anchors})
    return plan, inputs, anchors


def audit_seal(require_committed=False):
    if not (OUT / 'decision-freeze.json').exists(): raise ValueError('generation_not_sealed')
    for name in ('active-call.json', 'session-active.json', 'failure.json', 'execution.lock'):
        if (OUT / name).exists(): raise ValueError('generation_not_closed:' + name)
    plan, inputs, anchors = verified(require_committed, check_runtime=False)
    seal = read(OUT / 'decision-freeze.json'); generation = rows(OUT / 'generations.jsonl')
    chosen = read(OUT / 'selected-decisions.json'); sessions = rows(OUT / 'sessions.jsonl')
    validate_rows(plan, inputs, generation)
    if chosen != decisions(plan, inputs, anchors, generation): raise ValueError('selected_decisions_changed')
    if seal['status'] not in ('complete', 'time_budget_exhausted') or seal['hidden_labels_read_by_generation'] is not False:
        raise ValueError('seal_status')
    if seal['status'] == 'complete' and len(generation) != 96: raise ValueError('incomplete_complete_seal')
    if seal['new_calls'] != len(generation) or seal['new_output_tokens'] != sum(r['output_tokens'] for r in generation):
        raise ValueError('seal_costs')
    if len(sessions) != 1 or sessions[0]['status'] != seal['status']: raise ValueError('session_journal')
    session = sessions[0]
    start = datetime.fromisoformat(session['started_utc']); end = datetime.fromisoformat(session['generation_finished_utc'])
    deadline = start + timedelta(seconds=14400)
    if (datetime.fromisoformat(session['absolute_deadline_utc']) != deadline or not start <= end <= deadline
            or datetime.fromisoformat(session['ended_utc']) > deadline
            or not 0 <= session['wall_seconds'] <= 14400):
        raise ValueError('absolute_deadline_violation')
    if seal['status'] == 'time_budget_exhausted' and (deadline - end).total_seconds() > 31:
        raise ValueError('premature_budget_seal')
    files = {'plan.json': 'plan_sha256', 'inputs.json': 'inputs_sha256', 'cached-anchors.json': 'anchors_sha256',
             'selected-decisions.json': 'decisions_sha256'}
    bindings = {rel(OUT / file): sha(OUT / file) for file in files}
    for file, key in files.items():
        if sha(OUT / file) != seal[key]: raise ValueError('seal_hash:' + file)
    generation_sha = sha(OUT / 'generations.jsonl') if generation else None
    if generation_sha != seal['generation_sha256']: raise ValueError('generation_hash')
    selection_audit = read(OUT / 'selection-audit.json')
    if selection_audit != {'passed': True, 'records': len(generation), 'decisions': 144,
            'generation_sha256': generation_sha, 'decisions_sha256': seal['decisions_sha256'],
            'method': 'Pinned tokenizer output replay and CPU selection replay; no task execution'}:
        raise ValueError('selection_replay_audit')
    bindings.update(plan['source_sha256']); bindings.update(plan['parent_bindings'])
    for name in ('decision-freeze.json', 'selection-audit.json', 'sessions.jsonl', 'generations.jsonl', 'method-review.json'):
        if (OUT / name).exists(): bindings[rel(OUT / name)] = sha(OUT / name)
    check_bindings(bindings, require_committed)
    return {'plan': plan, 'inputs': inputs, 'decisions': chosen, 'bindings': bindings}


def generate():
    plan, inputs, anchors = verified(require_committed=True)
    for name in ('active-call.json', 'session-active.json', 'execution.lock', 'failure.json', 'generations.jsonl', 'sessions.jsonl', 'decision-freeze.json'):
        if (OUT / name).exists(): raise ValueError('no_automatic_restart:' + name)
    free = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], text=True).splitlines()[0])
    append(OUT / 'resource-checks.jsonl', {'time_utc': utc(), 'free_mib': free, 'guard_mib': 9216})
    if free < 9216:
        save(OUT / 'progress.json', {'status': 'deferred_insufficient_vram', 'free_mib': free, 'model_calls': 0}); return
    with (OUT / 'execution.lock').open('x') as stream: stream.write(str(os.getpid()))
    tick = time.monotonic(); start_utc = utc(); deadline = datetime.fromisoformat(start_utc) + timedelta(seconds=14400)
    session = {'pid': os.getpid(), 'started_utc': start_utc, 'absolute_deadline_utc': deadline.isoformat(), 'source_commit': base.git('rev-parse', 'HEAD')}
    save(OUT / 'session-active.json', session)
    records = []; status = 'failed'; finished = None; call_timer = None; seal = None
    def hard(kind):
        save(OUT / 'failure.json', {'type': kind, 'time_utc': utc(), 'wall_seconds': time.monotonic() - tick,
            'interrupted_cost': 'Input charged by active-call; output unknown0..1024, no automatic retry'}); os._exit(124)
    timer = threading.Timer(max(0, 14400 - (time.monotonic() - tick)), hard, args=('AbsoluteSessionDeadline',)); timer.daemon = True; timer.start()
    try:
        base.fingerprints(); os.environ['HF_HUB_OFFLINE'] = '1'; os.environ['TRANSFORMERS_OFFLINE'] = '1'
        from verifier_study.generation import LocalCausalLM
        from transformers import StoppingCriteria, StoppingCriteriaList
        model = LocalCausalLM(base.CFG['model_path'], base.CFG['model']); torch = model.torch
        for call in plan['schedule']:
            if time.monotonic() - tick >= 14370: status = 'time_budget_exhausted'; break
            inp = inputs[call['task_id'], call['arm']]
            if len(inp['input_ids']) + 1024 > plan['context_tokens']: raise ValueError('context_overflow')
            save(OUT / 'active-call.json', dict(call, input_tokens=len(inp['input_ids']), input_ids_sha256=inp['input_ids_sha256'], started_utc=utc()))
            token_ids = torch.tensor([inp['input_ids']], device='cuda'); mask = torch.ones_like(token_ids)
            torch.manual_seed(call['seed']); torch.cuda.manual_seed_all(call['seed']); torch.cuda.reset_peak_memory_stats()
            began = time.monotonic(); soft = min(300, 14370 - (began - tick))
            class Stop(StoppingCriteria):
                reached = False
                def __call__(self, input_ids, scores, **kwargs):
                    self.reached = time.monotonic() - began >= soft
                    return self.reached
            stop = Stop(); call_timer = threading.Timer(min(soft + 15, 14400 - (began - tick)), hard, args=('CallHardDeadline',)); call_timer.daemon = True; call_timer.start()
            with torch.inference_mode():
                output = model.model.generate(input_ids=token_ids, attention_mask=mask, max_new_tokens=1024,
                    stopping_criteria=StoppingCriteriaList([stop]), return_dict_in_generate=False,
                    output_scores=False, output_logits=False, **plan['sampling'])
            torch.cuda.synchronize(); values = output[0, len(inp['input_ids']):].tolist(); elapsed = time.monotonic() - began
            call_timer.cancel(); call_timer = None
            raw = model.tokenizer.decode(values, skip_special_tokens=False)
            record = dict(call, model=plan['model'], input_tokens=len(inp['input_ids']), input_ids_sha256=inp['input_ids_sha256'],
                output_ids=values, output_tokens=len(values), raw_output=raw, wall_seconds=elapsed,
                peak_vram_bytes=int(torch.cuda.max_memory_allocated()), cap_hit=len(values) == 1024,
                eos_seen=bool(values and values[-1] in plan['sampling']['eos_token_id']), soft_time_limit_reached=stop.reached,
                selection=extract_and_gate(inp['selection_prefix'] + raw, 'reasoning', inp['prelude'], inp['entry_point']))
            validate_rows(plan, inputs, records + [record]); append(OUT / 'generations.jsonl', record); records.append(record)
            (OUT / 'active-call.json').unlink()
            save(OUT / 'progress.json', {'status': 'running', 'new_calls': len(records), 'planned_new_calls': 96,
                'output_tokens': sum(r['output_tokens'] for r in records), 'session_seconds': time.monotonic() - tick, 'absolute_deadline_utc': deadline.isoformat()})
            print(len(records), call['task_id'], call['arm'], len(values), flush=True); del output, token_ids, mask
        else: status = 'complete'
        finished = utc()  # The absolute watchdog also covers replay and finalization.
        stored = rows(OUT / 'generations.jsonl')
        if stored != records or any(model.tokenizer.decode(r['output_ids'], skip_special_tokens=False) != r['raw_output'] for r in stored):
            raise ValueError('persisted_output_tokenizer_replay')
        chosen = decisions(plan, inputs, anchors, stored)
        save(OUT / 'selected-decisions.json', chosen)
        seal = {'status': status, 'time_utc': utc(), 'new_calls': len(records), 'new_output_tokens': sum(r['output_tokens'] for r in records),
            'hidden_labels_read_by_generation': False, 'generation_sha256': sha(OUT / 'generations.jsonl') if records else None}
        for name, key in [('plan.json', 'plan_sha256'), ('inputs.json', 'inputs_sha256'), ('cached-anchors.json', 'anchors_sha256'), ('selected-decisions.json', 'decisions_sha256')]:
            seal[key] = sha(OUT / name)
        save(OUT / 'selection-audit.json', {'passed': True, 'records': len(records), 'decisions': 144,
            'generation_sha256': seal['generation_sha256'], 'decisions_sha256': seal['decisions_sha256'],
            'method': 'Pinned tokenizer output replay and CPU selection replay; no task execution'})
    except BaseException as exc:
        save(OUT / 'failure.json', {'type': type(exc).__name__, 'time_utc': utc(), 'wall_seconds': time.monotonic() - tick, 'retry': 'No automatic retry'}); raise
    finally:
        if call_timer: call_timer.cancel()
        append(OUT / 'sessions.jsonl', dict(session, status=status, wall_seconds=time.monotonic() - tick, generation_finished_utc=finished, ended_utc=utc()))
        (OUT / 'session-active.json').unlink(); (OUT / 'execution.lock').unlink()
        timer.cancel()
    if time.monotonic() - tick > 14400:
        save(OUT / 'failure.json', {'type': 'FinalizationDeadline', 'time_utc': utc(), 'retry': 'No automatic retry'})
        raise ValueError('absolute_finalization_deadline')
    # Publish the seal only after durable closed-session evidence is available.
    save(OUT / 'decision-freeze.json', seal); save(OUT / 'progress.json', seal)
    print(json.dumps({'audit_passed': bool(audit_seal()), 'status': status}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('operation', choices=['prepare', 'verify', 'generate', 'audit']); args = parser.parse_args()
    if args.operation == 'prepare': prepare()
    elif args.operation == 'verify': verified(); print('Frozen trace-content inputs and source verified; no generation')
    elif args.operation == 'generate': generate()
    else: print(json.dumps({'passed': bool(audit_seal())}))
