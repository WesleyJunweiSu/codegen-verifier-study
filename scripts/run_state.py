"""Classify a run's journals into complete / attempted-lost / never-started calls.

Pure JSON reading. No model calls, no task execution, no hidden data, and the
original journals are never modified. `classify --write` adds one new file under
runs/<run>/recovery-01/; `summary` prints the project state for a new agent.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from verifier_study.journal import file_bindings, pid_alive, read, rel, rows, save, utc  # noqa: E402

STALE_HEARTBEAT_SECONDS = 90
VOLATILE_KEYS = ('observation',)


def _match(expected, row):
    return all(row.get(key) == value for key, value in expected.items())


def classify(run_dir, host_check=False, root=ROOT):
    """Deterministic `evidence` plus volatile `observation`; never writes."""
    run_dir = Path(run_dir)
    if not (run_dir / 'plan.json').exists():
        raise ValueError('plan_missing')
    plan = read(run_dir / 'plan.json')
    present = {name: (run_dir / name).exists() for name in (
        'decision-freeze.json', 'failure.json', 'sessions.jsonl', 'active-call.json',
        'session-active.json', 'execution.lock', 'heartbeat.json', 'progress.json', 'generations.jsonl')}
    records = rows(run_dir / 'generations.jsonl')
    schedule = plan.get('schedule')
    calls = {'complete': [], 'attempted_lost': [], 'never_started': []}
    if schedule is not None:
        if len(records) > len(schedule):
            raise ValueError('more_records_than_schedule')
        for index, (expected, row) in enumerate(zip(schedule, records)):
            if not _match(expected, row):
                raise ValueError('row_schedule_mismatch:' + str(index))
            calls['complete'].append({'index': index, **expected, 'output_tokens': row.get('output_tokens'),
                                      'input_tokens': row.get('input_tokens'), 'wall_seconds': row.get('wall_seconds')})
        next_index = len(records)
        active = read(run_dir / 'active-call.json') if present['active-call.json'] else None
        if active is not None:
            if next_index >= len(schedule) or not _match(schedule[next_index], active):
                raise ValueError('active_call_not_next_in_schedule')
            calls['attempted_lost'].append({'index': next_index, **schedule[next_index],
                'started_utc': active.get('started_utc'), 'input_tokens': active.get('input_tokens'),
                'input_ids_sha256': active.get('input_ids_sha256'),
                'output_token_bounds': [0, active.get('max_new_tokens', schedule[next_index].get('max_new_tokens'))],
                'runtime_seconds': None})
            next_index += 1
        calls['never_started'] = [{'index': i, **schedule[i]} for i in range(next_index, len(schedule))]
    per_arm = {}
    for row in records:
        arm = per_arm.setdefault(row.get('arm', row.get('stage', 'all')), {'calls': 0, 'input_tokens': 0, 'output_tokens': 0, 'wall_seconds': 0.0})
        arm['calls'] += 1
        arm['input_tokens'] += row.get('input_tokens', 0)
        arm['output_tokens'] += row.get('output_tokens', 0)
        arm['wall_seconds'] += row.get('wall_seconds', 0.0)
    session = read(run_dir / 'session-active.json') if present['session-active.json'] else None
    if present['decision-freeze.json']:
        state = 'sealed'
    elif present['failure.json']:
        state = 'failed_recorded'
    elif session is not None:
        state = 'session_open_unsealed'
    elif records:
        state = 'records_without_session'
    else:
        state = 'not_started'
    evidence = {
        'schema_version': 1, 'run_id': run_dir.name, 'observed_state': state,
        'artifacts_present': present,
        'original_session': session,
        'schedule': {'planned': len(schedule) if schedule is not None else None,
                     'complete': len(calls['complete']), 'attempted_lost': len(calls['attempted_lost']),
                     'never_started': len(calls['never_started'])} if schedule is not None else {'planned': None, 'note': 'plan has no fixed schedule'},
        'calls': calls,
        'recorded_cost': {'calls': len(records),
                          'input_tokens': sum(r.get('input_tokens', 0) for r in records),
                          'output_tokens': sum(r.get('output_tokens', 0) for r in records),
                          'wall_seconds': sum(r.get('wall_seconds', 0.0) for r in records),
                          'per_arm': per_arm},
        'lost_cost': [{'input_tokens': c['input_tokens'], 'output_token_bounds': c['output_token_bounds'],
                       'runtime_seconds': None} for c in calls['attempted_lost']],
        'evidence_files': file_bindings(root, run_dir),
        'policy': {'automatic_retries': 0, 'new_generation_under_this_run': False,
                   'original_deadline_reset': False, 'original_journals_modified': False},
    }
    now = datetime.now(timezone.utc)
    observation = {'observed_utc': now.isoformat(), 'host_check_performed': bool(host_check)}
    if session is not None and session.get('absolute_deadline_utc'):
        deadline = datetime.fromisoformat(session['absolute_deadline_utc'])
        observation['absolute_deadline_utc'] = deadline.isoformat()
        observation['deadline_expired'] = now > deadline
    if present['heartbeat.json']:
        beat = read(run_dir / 'heartbeat.json')
        age = (now - datetime.fromisoformat(beat['time_utc'])).total_seconds()
        observation['heartbeat_age_seconds'] = age
        observation['heartbeat_stale'] = age > STALE_HEARTBEAT_SECONDS
    else:
        observation['heartbeat_stale'] = None
    liveness = {}
    if host_check:
        for name, key in (('session-active.json', 'pid'), ('execution.lock', None)):
            if not present[name]:
                continue
            pid = session.get('pid') if key else int((run_dir / name).read_text().strip() or 0)
            liveness[name] = {'pid': pid, 'alive': pid_alive(pid)}
    observation['process_liveness'] = liveness if host_check else 'NOT_VERIFIED_no_host_check'
    return {'evidence': evidence, 'observation': observation}


def write_interruption_seal(run_dir, host_check=False, root=ROOT):
    result = classify(run_dir, host_check=host_check, root=root)
    if result['evidence']['observed_state'] == 'sealed':
        raise ValueError('run_already_sealed')
    target = Path(run_dir) / 'recovery-01' / 'interruption-seal.json'
    if target.exists():
        raise ValueError('interruption_seal_exists_no_overwrite')
    target.parent.mkdir(parents=True, exist_ok=True)
    save(target, result)
    return target, result


def summary(root=ROOT):
    state_path = Path(root) / 'state' / 'current.json'
    out = {'state_file': rel(root, state_path) if state_path.exists() else None}
    if state_path.exists():
        out['current'] = read(state_path)
    try:
        out['git_head'] = subprocess.check_output(['git', '-c', 'safe.directory=' + str(root), 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
        out['git_dirty_files'] = len(subprocess.check_output(['git', '-c', 'safe.directory=' + str(root), 'status', '--porcelain'], cwd=root, text=True).splitlines())
    except Exception as exc:  # noqa: BLE001
        out['git_head'] = 'NOT_VERIFIED:' + type(exc).__name__
    run_id = out.get('current', {}).get('current_run')
    if run_id and (Path(root) / 'runs' / run_id / 'plan.json').exists():
        live = classify(Path(root) / 'runs' / run_id, root=root)
        out['current_run_live'] = {'observed_state': live['evidence']['observed_state'],
                                   'schedule': live['evidence']['schedule'],
                                   'recorded_cost': {k: v for k, v in live['evidence']['recorded_cost'].items() if k != 'per_arm'},
                                   'observation': live['observation']}
    out['note'] = 'Windows processes, GPU memory and Actions are not checked here; see HANDOFF section 8.'
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    c = sub.add_parser('classify')
    c.add_argument('run_id')
    c.add_argument('--write', action='store_true', help='write runs/<run>/recovery-01/interruption-seal.json')
    c.add_argument('--host-check', action='store_true', help='check PID liveness on this host')
    sub.add_parser('summary')
    args = parser.parse_args()
    if args.operation == 'summary':
        print(json.dumps(summary(), ensure_ascii=False, indent=2))
        return
    run_dir = ROOT / 'runs' / args.run_id
    if args.write:
        target, result = write_interruption_seal(run_dir, host_check=args.host_check)
        print(json.dumps({'written': rel(ROOT, target), 'observed_state': result['evidence']['observed_state'],
                          'schedule': result['evidence']['schedule']}, indent=2))
    else:
        result = classify(run_dir, host_check=args.host_check)
        result['evidence']['calls'] = {k: len(v) for k, v in result['evidence']['calls'].items()}
        result['evidence']['evidence_files'] = len(result['evidence']['evidence_files'])
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
