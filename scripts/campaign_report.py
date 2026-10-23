#!/usr/bin/env python3
"""Read-only progress report for the cap8192 campaign: calls done, rates, anomalies and a time estimate.

    python -B scripts/campaign_report.py               # this checkout; on the host it sees the live session
    python -B scripts/campaign_report.py --root DIR    # another checkout, e.g. a worktree of the progress branch
    python -B scripts/campaign_report.py --json

Never writes, never loads the model, never runs git. The runner pushes to the progress branch only when it
prepares or closes a session, so a report built from that branch is current to the last session boundary;
only the host sees the running session's journals.

The estimate is generation time only. Thinking calls use the mean wall time of this campaign's thinking
calls once there are at least three, before that the cap at the 2026-10-22 static-cache rate (an upper
bound). Pool calls use this campaign's pool rate, before any pool row the rate of c1's own 406 calls (its
inherited rows include one call that spanned the October18 sleep).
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
from verifier_study.cap8192 import POOL, REASONING  # noqa: E402
from verifier_study.journal import read  # noqa: E402

BENCHMARK = 'runs/gpu-benchmark-20261022/benchmark.json'
STALE_HEARTBEATS = 4  # missed beats before a live session is flagged
MIN_THINKING_SAMPLE = 3


def live_rows(path):
    """Journal rows, ignoring an unfinished last line of a file that is still being appended to."""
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


def seconds_since(stamp, now):
    return (now - datetime.fromisoformat(stamp.replace('Z', '+00:00'))).total_seconds()


def rate(found):
    timed = [r for r in found if r.get('wall_seconds')]
    seconds = sum(r['wall_seconds'] for r in timed)
    return sum(r['output_tokens'] for r in timed) / seconds if seconds else None


def report(root=ROOT, now=None):
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    limits = exp.CFG['limits']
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
        entry = {'session': k, 'status': campaign.session_status(exp, k, root), 'calls': len(found),
                 'output_tokens': sum(r['output_tokens'] for r in found)}
        try:
            closed = exp.closed_by(run)
        except ValueError as exc:
            closed = 'invalid:' + str(exc)
        if not closed and (run / 'session-active.json').exists():
            entry['status'] = 'running'  # session_status reads only closing records
        active = read(run / 'active-call.json') if (run / 'active-call.json').exists() else None
        recorded = bool(active and found and all(found[-1].get(key) == active.get(key) for key in exp.CALL_KEYS))
        if active and closed and not recorded:
            lost.append(active)
            anomalies.append('lost_call:s%d:%s:%s' % (k, active['task_id'], active['arm']))
        elif active and not closed:
            entry['active_call'] = {key: active[key] for key in ('task_id', 'arm', 'call_index', 'max_new_tokens')}
            entry['active_call']['running_seconds'] = round(seconds_since(active['started_utc'], now))
            if entry['active_call']['running_seconds'] > limits['soft_call_seconds'] + limits['call_hard_grace_seconds']:
                anomalies.append('call_past_its_wall:s%d' % k)
        if (run / 'heartbeat.json').exists() and not closed:
            beat = read(run / 'heartbeat.json')
            entry['heartbeat_age_seconds'] = round(seconds_since(beat['time_utc'], now))
            if entry['heartbeat_age_seconds'] > STALE_HEARTBEATS * beat.get('interval_seconds', 15):
                anomalies.append('heartbeat_stale:s%d' % k)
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

    thinking = {r['task_id'] for r in new + lost if r['arm'] == REASONING}
    spent, calls = dict.fromkeys(ids, 0), dict.fromkeys(ids, 0)
    for r in c1 + new + lost:
        if r['arm'] == POOL:
            spent[r['task_id']] += r['max_new_tokens'] if r in lost else r['output_tokens']
            calls[r['task_id']] += 1
    open_pool = {t: limits['pool_output_per_task'] - spent[t] for t in ids
                 if spent[t] < limits['pool_output_per_task'] and calls[t] < limits['pool_calls_per_task']}
    think_rows = [r for r in new if r['arm'] == REASONING and r.get('wall_seconds')]
    if len(think_rows) >= MIN_THINKING_SAMPLE:
        think_seconds, think_basis = sum(r['wall_seconds'] for r in think_rows) / len(think_rows), 'campaign_mean'
    else:
        bench = read(root / BENCHMARK)['tests']['static_cache_8192']['tokens_per_second']
        think_seconds, think_basis = limits['reasoning_output'] / bench, 'cap_at_benchmark_rate_upper_bound'
    pool_rate = rate([r for r in new if r['arm'] == POOL])
    pool_basis = 'campaign' if pool_rate else 'c1'
    pool_rate = pool_rate or rate(live_rows(root / exp.CFG['c1']['run'] / 'generations.jsonl'))
    remaining = (len(ids) - len(thinking)) * think_seconds + sum(open_pool.values()) / pool_rate
    session_hours = (limits['session_seconds'] - limits['closing_reserve_seconds']) / 3600
    stop = next((e for e in reversed(log) if e.get('step') == 'stop'), None)
    started = next((e for e in reversed(log) if e.get('step') == 'start'), None)
    if stop and started and log.index(stop) > log.index(started) and stop.get('reason') != 'schedule_complete':
        anomalies.append('stopped:' + stop['reason'])
    anomalies += ['push_failed:%s' % e['time_utc'] for e in log if e.get('step') == 'push_failed']
    probe = exp.probe_dir(root) / 'probe.json'
    return {'campaign_id': spec['campaign_id'], 'generated_utc': now.isoformat(),
            'runner_lock': (out / 'campaign.lock').exists(),
            'last_log': log[-1] if log else None,
            'probe': read(probe).get('ready') if probe.exists() else None,
            'sessions': sessions,
            'tasks': {'total': len(ids), 'thinking_done': len(thinking),
                      'pool_done': len(ids) - len(open_pool),
                      'both_done': sum(1 for t in ids if t in thinking and t not in open_pool)},
            'new_output_tokens': {arm: sum(r['output_tokens'] for r in new if r['arm'] == arm) for arm in (REASONING, POOL)},
            'tokens_per_second': {REASONING: rate([r for r in new if r['arm'] == REASONING]), POOL: rate([r for r in new if r['arm'] == POOL])},
            'estimate': {'thinking_calls_left': len(ids) - len(thinking), 'thinking_seconds_each': round(think_seconds),
                         'thinking_basis': think_basis, 'pool_tokens_left': sum(open_pool.values()),
                         'pool_tokens_per_second': round(pool_rate, 2), 'pool_basis': pool_basis,
                         'generation_hours_left': round(remaining / 3600, 2),
                         'sessions_left_at_least': math.ceil(remaining / 3600 / session_hours)},
            'lost_calls': len(lost), 'anomalies': anomalies}


def text(r):
    est, tasks, rates = r['estimate'], r['tasks'], r['tokens_per_second']
    lines = ['campaign %s  runner %s  probe %s' % (r['campaign_id'], 'running' if r['runner_lock'] else 'not running',
                                                  {True: 'ready', False: 'NOT READY', None: 'not run'}[r['probe']])]
    for s in r['sessions']:
        line = 'session %d: %s, %d calls, %d tokens' % (s['session'], s['status'], s['calls'], s['output_tokens'])
        if 'active_call' in s:
            a = s['active_call']
            line += '; now %s %s call %d for %d s' % (a['task_id'], a['arm'], a['call_index'], a['running_seconds'])
        if 'heartbeat_age_seconds' in s:
            line += '; heartbeat %d s ago' % s['heartbeat_age_seconds']
        lines.append(line)
    lines.append('tasks: thinking %d/%d, pool %d/%d, both %d/%d' % (
        tasks['thinking_done'], tasks['total'], tasks['pool_done'], tasks['total'], tasks['both_done'], tasks['total']))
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
