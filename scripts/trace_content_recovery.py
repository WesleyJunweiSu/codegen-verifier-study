"""Reviewed partial seal for the interrupted October17 trace-content run.

The original generator (scripts/trace_content.py) and its journals stay frozen.
This module adds, under runs/bigcode-trace-content-20261017/recovery-01/:

  interruption-seal.json   deterministic classification from scripts/run_state.py
  recovery-review.json     human/user-authorized disposition; refuses sealing while
                           status is still `proposed_pending_review`
  selected-decisions.json  all144 decisions; 45 unreached control calls are `missing`
  selection-audit.json, decision-freeze.json   CPU-only seal of the 51 saved calls

No model calls, no new generation, no retry of the lost BigCodeBench/963 filler
call, no reset of the expired four-hour deadline, no hidden data. Scoring then
treats every missing control as `unknown` through the unchanged scorer.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from verifier_study.journal import check_bindings, read, rel, rows, save, sha, utc  # noqa: E402
from verifier_study.trace_content import decisions, validate_rows  # noqa: E402
import run_state  # noqa: E402

RUN_ID = 'bigcode-trace-content-20261017'
OUT = ROOT / 'runs' / RUN_ID
REC = OUT / 'recovery-01'
PROPOSED = 'proposed_pending_review'
REVIEWED = 'reviewed_interrupted_partial_seal'
INTERRUPTED_STATUS = 'interrupted_partial'
ORIGINAL_LIMIT_SECONDS = 14400
VOLATILE = ('observation',)


def _frozen_interruption_evidence():
    """The original directory must still look interrupted; nothing may have been faked."""
    for name in ('decision-freeze.json', 'sessions.jsonl', 'failure.json', 'selected-decisions.json', 'selection-audit.json'):
        if (OUT / name).exists():
            raise ValueError('original_run_not_interrupted:' + name)
    for name in ('active-call.json', 'session-active.json', 'execution.lock', 'generations.jsonl', 'plan.json'):
        if not (OUT / name).exists():
            raise ValueError('interruption_evidence_missing:' + name)


def propose(reviewer='', user_authorization=''):
    """Write interruption-seal.json and a review template; refuses to overwrite."""
    _frozen_interruption_evidence()
    if (REC / 'recovery-review.json').exists():
        raise ValueError('review_exists_no_overwrite')
    target, classified = run_state.write_interruption_seal(OUT, root=ROOT)
    evidence = classified['evidence']
    if evidence['observed_state'] != 'session_open_unsealed':
        raise ValueError('unexpected_state:' + evidence['observed_state'])
    session = evidence['original_session']
    deadline = datetime.fromisoformat(session['started_utc']) + timedelta(seconds=ORIGINAL_LIMIT_SECONDS)
    if datetime.fromisoformat(session['absolute_deadline_utc']) != deadline:
        raise ValueError('original_deadline_mismatch')
    bindings = {f['path']: f['sha256'] for f in evidence['evidence_files']}
    bindings[rel(ROOT, target)] = sha(target)
    plan = read(OUT / 'plan.json')
    bindings.update(plan['source_sha256'])
    review = {
        'status': PROPOSED, 'reviewer': reviewer or None, 'user_authorization': user_authorization or None,
        'proposed_utc': utc(), 'run_id': RUN_ID, 'kind': 'interrupted_partial_seal_no_new_generation',
        'automatic_retries': 0, 'new_generation': False, 'original_deadline_reset': False,
        'absolute_deadline_utc': deadline.isoformat(),
        'completed_calls': evidence['schedule']['complete'],
        'attempted_lost_calls': evidence['schedule']['attempted_lost'],
        'never_started_calls': evidence['schedule']['never_started'],
        'lost_call': evidence['calls']['attempted_lost'][0] if evidence['calls']['attempted_lost'] else None,
        'recorded_output_tokens': evidence['recorded_cost']['output_tokens'],
        'lost_output_token_bounds': [0, 1024],
        'disposition': 'Seal the 51 saved calls as-is; every unreached filler/empty call becomes a missing decision '
                       'scored as unknown; the lost BigCodeBench/963 filler attempt is never retried; cached '
                       'saved_prefix anchors and old 509/1039/657 unknowns are unchanged; the scoring ceilings '
                       '(4x12 tasks, 144 programs, 9600 driver seconds) are unchanged.',
        'required_before_seal': [
            'User sets status to ' + REVIEWED + ' and fills reviewer/user_authorization',
            'Runtime owner confirms no worker/helper process on the Windows host',
            'All bindings below still match (python -B scripts/trace_content_recovery.py verify)'],
        'bindings': bindings,
        'tokenizer_replay': 'Optional on the Windows host: python -B scripts/trace_content_recovery.py replay',
    }
    save(REC / 'recovery-review.json', review)
    return review


def _helper_owned(name):
    """Paths the completion helper rewrites after the seal (status, restarts, receipts).

    They describe the old helper process, not generation evidence. Their original
    hashes stay recorded in interruption-seal.json; post-seal audits skip them so a
    restarted helper or the scorer can write without invalidating the seal.
    """
    prefix = rel(ROOT, OUT) + '/'
    if not name.startswith(prefix):
        return False
    local = name[len(prefix):]
    return local.startswith('completion/') or local == 'continuation-state.json'


def verify_review(require_committed=False, sealed=False):
    """Before the seal every recorded file must be unchanged; after it, only generation evidence.

    sealed=True ignores helper-owned paths and files created after the proposal
    (score inputs, receipts, analysis); every other recorded file must still match.
    """
    _frozen_interruption_evidence()
    review = read(REC / 'recovery-review.json')
    if review['automatic_retries'] != 0 or review['new_generation'] is not False or review['original_deadline_reset'] is not False:
        raise ValueError('recovery_policy_changed')
    check_bindings(ROOT, {k: v for k, v in review['bindings'].items() if not (sealed and _helper_owned(k))}, require_committed)
    recorded = read(REC / 'interruption-seal.json')
    current = run_state.classify(OUT, root=ROOT)['evidence']
    if sealed:
        now = {f['path']: f['sha256'] for f in current['evidence_files']}
        for f in recorded['evidence']['evidence_files']:
            if not _helper_owned(f['path']) and now.get(f['path']) != f['sha256']:
                raise ValueError('interruption_evidence_changed:' + f['path'])
        same = all(recorded['evidence'][k] == current[k] for k in recorded['evidence'] if k != 'evidence_files')
    else:
        same = recorded['evidence'] == current
    if not same:
        raise ValueError('interruption_evidence_changed')
    session = recorded['evidence']['original_session']
    expected = datetime.fromisoformat(session['started_utc']) + timedelta(seconds=ORIGINAL_LIMIT_SECONDS)
    if datetime.fromisoformat(review['absolute_deadline_utc']) != expected:
        raise ValueError('budget_reset')
    return review, recorded


def _verified_plan(require_committed):
    import trace_content as original
    return original.verified(require_committed=require_committed, check_runtime=False)


def seal(require_committed=True):
    """CPU-only seal of the existing 51 records; refuses without a reviewed disposition."""
    review, recorded = verify_review(require_committed)
    if review['status'] != REVIEWED or not review.get('reviewer') or not review.get('user_authorization'):
        raise ValueError('review_not_approved')
    if (REC / 'decision-freeze.json').exists():
        raise ValueError('already_sealed')
    plan, inputs, anchors = _verified_plan(require_committed)
    generation = rows(OUT / 'generations.jsonl')
    validate_rows(plan, inputs, generation)
    if len(generation) != review['completed_calls']:
        raise ValueError('record_count_changed')
    chosen = decisions(plan, inputs, anchors, generation)
    missing = [d for d in chosen if d['source'] == 'missing']
    if len(missing) != review['attempted_lost_calls'] + review['never_started_calls']:
        raise ValueError('missing_decision_count')
    save(REC / 'selected-decisions.json', chosen)
    generation_sha = sha(OUT / 'generations.jsonl')
    audit = {'passed': True, 'records': len(generation), 'decisions': 144, 'missing_decisions': len(missing),
             'generation_sha256': generation_sha, 'decisions_sha256': sha(REC / 'selected-decisions.json'),
             'method': 'CPU selection replay (extract_and_gate) against saved raw_output; tokenizer replay is a separate optional record',
             'tokenizer_replay_verified': (REC / 'tokenizer-replay.json').exists()}
    save(REC / 'selection-audit.json', audit)
    freeze = {'status': INTERRUPTED_STATUS, 'time_utc': utc(), 'new_calls': len(generation),
              'new_output_tokens': sum(r['output_tokens'] for r in generation),
              'attempted_lost_calls': review['attempted_lost_calls'], 'never_started_calls': review['never_started_calls'],
              'lost_output_token_bounds': review['lost_output_token_bounds'],
              'hidden_labels_read_by_generation': False, 'generation_sha256': generation_sha,
              'plan_sha256': sha(OUT / 'plan.json'), 'inputs_sha256': sha(OUT / 'inputs.json'),
              'anchors_sha256': sha(OUT / 'cached-anchors.json'), 'decisions_sha256': audit['decisions_sha256'],
              'interruption_seal_sha256': sha(REC / 'interruption-seal.json'),
              'recovery_review_sha256': sha(REC / 'recovery-review.json'),
              'original_absolute_deadline_utc': review['absolute_deadline_utc'],
              'original_journals_modified': False}
    save(REC / 'decision-freeze.json', freeze)
    return freeze


def replay():
    """Optional: pinned-tokenizer replay of saved output_ids on the Windows host."""
    import os
    import bigcode_budget as base
    base.fingerprints()
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(base.CFG['model_path'], local_files_only=True)
    generation = rows(OUT / 'generations.jsonl')
    mismatches = [r['task_id'] + '/' + r['arm'] for r in generation
                  if tokenizer.decode(r['output_ids'], skip_special_tokens=False) != r['raw_output']]
    save(REC / 'tokenizer-replay.json', {'passed': not mismatches, 'records': len(generation), 'mismatches': mismatches,
                                        'generation_sha256': sha(OUT / 'generations.jsonl'), 'time_utc': utc()})
    if mismatches:
        raise ValueError('tokenizer_replay_mismatch')


def audit_interrupted_seal(require_committed=False):
    """Mirror of trace_content.audit_seal for the reviewed partial seal.

    Returns the same shape ({'plan','inputs','decisions','bindings'}) plus
    'seal', 'session' and 'mode' so scoring and analysis can consume it.
    """
    if not (REC / 'decision-freeze.json').exists():
        raise ValueError('generation_not_sealed')
    review, recorded = verify_review(require_committed, sealed=True)
    if review['status'] != REVIEWED:
        raise ValueError('review_not_approved')
    plan, inputs, anchors = _verified_plan(require_committed)
    freeze = read(REC / 'decision-freeze.json')
    generation = rows(OUT / 'generations.jsonl')
    chosen = read(REC / 'selected-decisions.json')
    validate_rows(plan, inputs, generation)
    if chosen != decisions(plan, inputs, anchors, generation):
        raise ValueError('selected_decisions_changed')
    if freeze['status'] != INTERRUPTED_STATUS or freeze['hidden_labels_read_by_generation'] is not False:
        raise ValueError('seal_status')
    if freeze['new_calls'] != len(generation) or freeze['new_output_tokens'] != sum(r['output_tokens'] for r in generation):
        raise ValueError('seal_costs')
    if freeze['new_calls'] + freeze['attempted_lost_calls'] + freeze['never_started_calls'] != len(plan['schedule']):
        raise ValueError('seal_schedule_accounting')
    files = {OUT / 'plan.json': 'plan_sha256', OUT / 'inputs.json': 'inputs_sha256', OUT / 'cached-anchors.json': 'anchors_sha256',
             REC / 'selected-decisions.json': 'decisions_sha256', OUT / 'generations.jsonl': 'generation_sha256',
             REC / 'interruption-seal.json': 'interruption_seal_sha256', REC / 'recovery-review.json': 'recovery_review_sha256'}
    for path, key in files.items():
        if sha(path) != freeze[key]:
            raise ValueError('seal_hash:' + path.name)
    audit = read(REC / 'selection-audit.json')
    if (audit['passed'] is not True or audit['records'] != len(generation) or audit['decisions'] != 144
            or audit['generation_sha256'] != freeze['generation_sha256'] or audit['decisions_sha256'] != freeze['decisions_sha256']):
        raise ValueError('selection_replay_audit')
    bindings = {rel(ROOT, path): sha(path) for path in files}
    bindings.update(plan['source_sha256'])
    bindings.update(plan['parent_bindings'])
    bindings.update({k: v for k, v in review['bindings'].items() if not _helper_owned(k)})
    for name in ('decision-freeze.json', 'selection-audit.json', 'tokenizer-replay.json'):
        if (REC / name).exists():
            bindings[rel(ROOT, REC / name)] = sha(REC / name)
    bindings[rel(ROOT, OUT / 'method-review.json')] = sha(OUT / 'method-review.json')
    check_bindings(ROOT, bindings, require_committed)
    session = dict(recorded['evidence']['original_session'], status='interrupted_host_loss', wall_seconds=None,
                   last_recorded_session_seconds=read(OUT / 'progress.json').get('session_seconds'))
    return {'plan': plan, 'inputs': inputs, 'decisions': chosen, 'bindings': bindings,
            'seal': freeze, 'session': session, 'mode': INTERRUPTED_STATUS,
            'tokenizer_replay_verified': audit.get('tokenizer_replay_verified', False)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['propose', 'verify', 'seal', 'replay', 'audit'])
    parser.add_argument('--reviewer', default='')
    parser.add_argument('--user-authorization', default='')
    parser.add_argument('--uncommitted', action='store_true', help='skip HEAD binding checks (local review only)')
    args = parser.parse_args()
    committed = not args.uncommitted
    if args.operation == 'propose':
        review = propose(args.reviewer, args.user_authorization)
        print(json.dumps({k: review[k] for k in ('status', 'completed_calls', 'attempted_lost_calls', 'never_started_calls', 'recorded_output_tokens')}, indent=2))
    elif args.operation == 'verify':
        review, _ = verify_review(committed, sealed=(REC / 'decision-freeze.json').exists())
        print(json.dumps({'status': review['status'], 'bindings_verified': len(review['bindings'])}, indent=2))
    elif args.operation == 'seal':
        print(json.dumps(seal(committed), indent=2))
    elif args.operation == 'replay':
        replay()
        print('tokenizer replay recorded')
    else:
        print(json.dumps({'passed': bool(audit_interrupted_seal(committed))}))


if __name__ == '__main__':
    main()
