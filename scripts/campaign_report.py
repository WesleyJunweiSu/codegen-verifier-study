#!/usr/bin/env python3
"""Read-only progress report for the cap8192 campaign: calls done, rates, anomalies and a time estimate.

    python -B scripts/campaign_report.py               # this checkout; on the host it sees the live session
    python -B scripts/campaign_report.py --root DIR    # another checkout, e.g. a worktree of the progress branch
    python -B scripts/campaign_report.py --json

Never writes, never loads the model, never runs git. The runner pushes to the progress branch only when it
prepares or closes a session, so a report built from that branch is current to the last session boundary;
only the host sees the running session's journals.

Safe beside a live session on Windows. Python's open() there refuses delete sharing, so a reader holding a
file the session is about to replace or delete would make that write fail and end the session. The live
session replaces heartbeat.json every few seconds and deletes active-call.json after every call, and the
runner deletes campaign.lock when it stops: the report only stats those (age from the modification time)
and opens nothing but append-only journals and files no live process changes. The running call is the
schedule's next call after the recorded rows, which is what the session is running.

The estimate is generation time only. Thinking calls use the mean wall time of this campaign's thinking
calls once there are at least three; before that, every call running to the cap at the 2026-10-22
static-cache rate (pessimistic, not a bound: a call can also run to the 1,500 s wall). Pool calls use this
campaign's pool rate; before any pool row, the rate of c1's own 406 calls (its inherited rows include one
call that spanned the October18 sleep).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

import campaign  # noqa: E402
import cap8192 as exp  # noqa: E402
from verifier_study.cap8192 import POOL, REASONING, next_call  # noqa: E402
from verifier_study.journal import pid_alive, process_image, read  # noqa: E402

BENCHMARK = 'runs/gpu-benchmark-20261022/benchmark.json'
STALE_HEARTBEATS = 4  # missed beats before a live session is flagged
MIN_THINKING_SAMPLE = 3


def live_rows(path):
    """Rows of an append-only journal, ignoring an unfinished last line that is still being written."""
    path = Path(path)
    if not path.exists():
        return []
    lines = [line for line in path.read_text(encoding='utf-8').splitlines() if line]
    found = []
    for i, line in enumerate(lines):
        try:
            found.append(json.loads(line))
        except ValueError:
            if i < len(lines) - 1:
                raise
    return found


def age(path, now):
    """Seconds since the file was last written, from stat only (never opened); None if it is gone."""
    try:
        return round(now.timestamp() - Path(path).stat().st_mtime)
    except FileNotFoundError:
        return None


def rate(found):
    timed = [r for r in found if r.get('wall_seconds')]
    seconds = sum(r['wall_seconds'] for r in timed)
    return sum(r['output_tokens'] for r in timed) / seconds if seconds else None


def session_status(k, run, root):
    """campaign.session_status, except that a session which has not started is read from file names only:
    the deferral path replaces that session's progress.json when it defers again."""
    if exp.started(run) or (run / 'failure.json').exists() or (run / 'decision-freeze.json').exists():
        return campaign.session_status(exp, k, root)
    if (run / 'progress.json').exists():
        return 'deferred_insufficient_vram'  # the only writer of progress.json before a session starts
    if (run / 'refusals.jsonl').exists():
        return 'refused_before_start:' + live_rows(run / 'refusals.jsonl')[-1]['error']
    return 'prepared' if (run / 'plan.json').exists() else 'absent'


def runner_alive(pid):
    """As release-lock decides: alive, and not a different program that reused the number."""
    if pid_alive(pid) is False:
        return False
    image = process_image(pid)
    return image is None or 'python' in image.lower()


def runner_state(out, log):
    """From the log, plus the lock's existence and the logging pid on the host. The lock is not committed,
    so on a progress-branch checkout a running runner and one that died without a stop record look alike."""
    starts = [i for i, e in enumerate(log) if e.get('step') == 'start']
    if not starts:
        return 'not_started'
    stops = [e for e in log[starts[-1]:] if e.get('step') == 'stop']
    if stops:
        return 'stopped:' + stops[-1]['reason']
    if (out / 'campaign.lock').exists():
        return 'running' if runner_alive(log[-1].get('pid')) else 'lock_without_live_runner'
    return 'started_no_stop_logged'


def report(root=ROOT, now=None):
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    limits = exp.CFG['limits']
    beat_limit = STALE_HEARTBEATS * limits['heartbeat_seconds']
    spec = campaign.load_spec(root)
    out = campaign.campaign_dir(spec, root)
    log = live_rows(out / 'campaign-log.jsonl')
    ids = exp.task_ids(root)
    c1 = exp.c1_rows(root)
    sessions, new, lost, anomalies = [], [], [], []
    for k in range(1, limits['max_sessions'] + 1):
        run = exp.session_dir(k, root)
        if not run.exists():
            continue
        found = live_rows(run / 'generations.jsonl')
        entry = {'session': k, 'status': session_status(k, run, root), 'calls': len(found),
                 'output_tokens': sum(r['output_tokens'] for r in found)}
        try:
            closed = exp.closed_by(run)
        except ValueError as exc:
            closed = 'invalid:' + str(exc)
        entry['closed'] = bool(closed)
        if closed and (run / 'active-call.json').exists():  # nothing writes a closed session's call record
            active = read(run / 'active-call.json')
            if not (found and all(found[-1].get(key) == active.get(key) for key in exp.CALL_KEYS)):
                try:
                    lost.append(exp.lost_entry(exp.CFG, ids, c1 + new + lost, found, active))
                    anomalies.append('lost_call:s%d:%s:%s' % (k, active['task_id'], active['arm']))
                except ValueError as exc:
                    anomalies.append('%s:s%d' % (exc, k))
        elif not closed and (run / 'session-active.json').exists():
            entry['heartbeat_age_seconds'] = age(run / 'heartbeat.json', now)
            if entry['heartbeat_age_seconds'] is not None and entry['heartbeat_age_seconds'] <= beat_limit:
                entry['status'] = 'running'
            else:
                anomalies.append('heartbeat_stale:s%d' % k)
            running = age(run / 'active-call.json', now)
            call = next_call(exp.CFG, ids, c1 + new + lost, found)
            if running is not None and call is not None:
                entry['active_call'] = {key: call[key] for key in ('task_id', 'arm', 'call_index', 'max_new_tokens')}
                entry['active_call']['running_seconds'] = running
                if running > limits['soft_call_seconds'] + limits['call_hard_grace_seconds']:
                    anomalies.append('call_past_its_wall:s%d' % k)
        if (run / 'failure.json').exists():
            anomalies.append('failure:s%d:%s' % (k, read(run / 'failure.json').get('type')))
        for r in found:
            label = 's%d:%s:%s' % (k, r['task_id'], r['arm'])
            if r.get('soft_time_limit_reached'):
                anomalies.append('wall_cut:' + label)
            if r.get('peak_vram_bytes', 0) > limits['guard_peak_vram_bytes']:
                anomalies.append('over_vram_guard:' + label)
            if (r['output_tokens'] >= limits['guard_min_tokens'] and r.get('wall_seconds')
                    and r['output_tokens'] / r['wall_seconds'] < limits['guard_min_tokens_per_second']):
                anomalies.append('slow_call:' + label)
        new.extend(found)
        sessions.append(entry)

    thinking = {r['task_id'] for r in new if r['arm'] == REASONING}
    thinking_lost = {r['task_id'] for r in lost if r['arm'] == REASONING}  # charged, never reissued
    spent, calls = dict.fromkeys(ids, 0), dict.fromkeys(ids, 0)
    for r in c1 + new + lost:
        if r['arm'] == POOL:
            spent[r['task_id']] += r['output_tokens']  # a lost entry carries its cap
            calls[r['task_id']] += 1
    open_pool = {t: limits['pool_output_per_task'] - spent[t] for t in ids
                 if spent[t] < limits['pool_output_per_task'] and calls[t] < limits['pool_calls_per_task']}
    think_rows = [r for r in new if r['arm'] == REASONING and r.get('wall_seconds')]
    if len(think_rows) >= MIN_THINKING_SAMPLE:
        think_seconds, think_basis = sum(r['wall_seconds'] for r in think_rows) / len(think_rows), 'campaign_mean'
    else:
        bench = read(root / BENCHMARK)['tests']['static_cache_8192']['tokens_per_second']
        think_seconds, think_basis = limits['reasoning_output'] / bench, 'every_call_to_the_cap_at_benchmark_rate'
    pool_rate = rate([r for r in new if r['arm'] == POOL])
    pool_basis = 'campaign' if pool_rate else 'c1'
    pool_rate = pool_rate or rate(live_rows(root / exp.CFG['c1']['run'] / 'generations.jsonl'))
    thinking_left = len(ids) - len(thinking | thinking_lost)
    remaining = thinking_left * think_seconds + sum(open_pool.values()) / pool_rate
    session_hours = (limits['session_seconds'] - limits['closing_reserve_seconds']) / 3600
    sessions_left = math.ceil(remaining / 3600 / session_hours)
    approval = out / 'campaign-approval.json'
    approved = min(read(approval)['max_sessions'], limits['max_sessions']) if approval.exists() else None
    if approved is not None and remaining and sum(s['closed'] for s in sessions) + sessions_left > approved:
        anomalies.append('estimate_needs_more_sessions_than_approved:%d' % approved)
    runner = runner_state(out, log)
    if runner == 'lock_without_live_runner' or (runner.startswith('stopped:')
                                                and runner != 'stopped:schedule_complete'):
        anomalies.append(runner)
    anomalies += ['%s:%s' % (e['step'], e['time_utc']) for e in log if e.get('step') in ('push_failed', 'commit_failed')]
    probe = exp.probe_dir(root) / 'probe.json'
    return {'campaign_id': spec['campaign_id'], 'generated_utc': now.isoformat(), 'runner': runner,
            'last_log': log[-1] if log else None,
            'probe': read(probe).get('ready') if probe.exists() else None,
            'approved_sessions': approved,
            'sessions': sessions,
            'tasks': {'total': len(ids), 'thinking_done': len(thinking), 'thinking_lost': len(thinking_lost),
                      'pool_done': len(ids) - len(open_pool),
                      'both_done': sum(1 for t in ids if t in thinking | thinking_lost and t not in open_pool)},
            'new_output_tokens': {arm: sum(r['output_tokens'] for r in new if r['arm'] == arm) for arm in (REASONING, POOL)},
            'tokens_per_second': {REASONING: rate([r for r in new if r['arm'] == REASONING]), POOL: rate([r for r in new if r['arm'] == POOL])},
            'estimate': {'thinking_calls_left': thinking_left, 'thinking_seconds_each': round(think_seconds),
                         'thinking_basis': think_basis, 'pool_tokens_left': sum(open_pool.values()),
                         'pool_tokens_per_second': round(pool_rate, 2), 'pool_basis': pool_basis,
                         'generation_hours_left': round(remaining / 3600, 2),
                         'sessions_left_at_least': sessions_left},
            'lost_calls': len(lost), 'anomalies': anomalies}


def text(r):
    est, tasks, rates = r['estimate'], r['tasks'], r['tokens_per_second']
    lines = ['campaign %s  runner %s  probe %s' % (r['campaign_id'], r['runner'],
                                                  {True: 'ready', False: 'NOT READY', None: 'not run'}[r['probe']])]
    for s in r['sessions']:
        line = 'session %d: %s, %d calls, %d tokens' % (s['session'], s['status'], s['calls'], s['output_tokens'])
        if 'active_call' in s:
            a = s['active_call']
            line += '; on %s %s call %d for %d s' % (a['task_id'], a['arm'], a['call_index'], a['running_seconds'])
        if s.get('heartbeat_age_seconds') is not None:
            line += '; heartbeat %d s ago' % s['heartbeat_age_seconds']
        lines.append(line)
    lines.append('tasks: thinking %d/%d (%d lost), pool %d/%d, both %d/%d' % (
        tasks['thinking_done'], tasks['total'], tasks['thinking_lost'], tasks['pool_done'], tasks['total'],
        tasks['both_done'], tasks['total']))
    lines.append('new tokens: thinking %d (%s tok/s), pool %d (%s tok/s)' % (
        r['new_output_tokens'][REASONING], '%.1f' % rates[REASONING] if rates[REASONING] else '-',
        r['new_output_tokens'][POOL], '%.1f' % rates[POOL] if rates[POOL] else '-'))
    lines.append('left: %d thinking calls x %d s (%s), %d pool tokens at %.1f tok/s (%s) = %.1f h of generation, '
                 'at least %d more session(s)' % (est['thinking_calls_left'], est['thinking_seconds_each'],
                                                  est['thinking_basis'], est['pool_tokens_left'],
                                                  est['pool_tokens_per_second'], est['pool_basis'],
                                                  est['generation_hours_left'], est['sessions_left_at_least']))
    lines.append('anomalies: ' + (', '.join(r['anomalies']) if r['anomalies'] else 'none'))
    if r['last_log']:
        lines.append('last log: %s %s' % (r['last_log'].get('step'), r['last_log'].get('time_utc')))
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default=str(ROOT), help='checkout to read (default: this one)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    result = report(Path(args.root))
    print(json.dumps(result, indent=1) if args.json else text(result))


if __name__ == '__main__':
    main()
