#!/usr/bin/env python3
"""Unattended multi-session campaign on the Windows host, under one owner approval.

A campaign is the owner-approved sequence probe -> session 1 -> session 2 -> ... of one frozen
experiment (configs/campaign-*.json names it and its adapter module). The runner never retries,
never restarts a session that left a journal, never lowers a guard and never changes a frozen
source. It stops and waits for the owner on anything but a clean `time_budget_exhausted`.

approve --by NAME   The owner's one signature: binds the campaign spec, the card, the experiment
                    config and every frozen source hash. Commit and push it before `run`.
run                 Wrap in keep_awake: `python -B -X utf8 scripts/keep_awake.py -- python -B -X utf8
                    scripts/campaign.py run`. Per session: prepare, derived method review, commit,
                    preflight, generate through launch_bounded, commit, push. Progress lands on main
                    after every step, so the project can watch without anyone pasting output.
status              Read-only summary of the campaign log and every session directory.
stop                Ask a running campaign to stop before its next session (the current session
                    finishes normally). A later `run` ignores requests made before it started.
release-lock --by NAME   After a runner died: the owner confirms no runner is alive.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from verifier_study.journal import append, read, rel, rows, save, sha, utc  # noqa: E402

SPEC = 'configs/campaign-cap8192.json'
CONTINUE = 'time_budget_exhausted'
DONE = 'schedule_complete'


def load_spec(root=ROOT, spec=SPEC):
    value = read(Path(root) / spec)
    if value.get('schema_version') != 1:
        raise ValueError('campaign_spec_version')
    return value


def adapter(spec):
    return importlib.import_module(spec['adapter'])


def campaign_dir(spec, root=ROOT):
    return Path(root) / 'runs' / (spec['campaign_id'] + '-campaign')


def frozen_sources(spec, root=ROOT):
    """Every path whose bytes the approval binds: the adapter's sources plus the campaign's own."""
    names = sorted(set(adapter(spec).SOURCES) | {SPEC, 'scripts/campaign.py', 'scripts/launch_bounded.py',
                                                  'scripts/keep_awake.py'})
    return {name: sha(Path(root) / name) for name in names}


class Repo:
    """The host checkout. Commits only campaign and session directories; pushes to main."""

    def __init__(self, root=ROOT):
        self.root = Path(root)

    def _git(self, *args, check=True):
        return subprocess.run(['git', '-c', 'safe.directory=' + self.root.as_posix(), *args], cwd=self.root,
                              capture_output=True, text=True, check=check)

    def committed_sha(self, name):
        import hashlib
        raw = subprocess.run(['git', '-c', 'safe.directory=' + self.root.as_posix(), 'show', 'HEAD:' + name],
                             cwd=self.root, capture_output=True, check=True).stdout
        return hashlib.sha256(raw).hexdigest()

    def commit(self, paths, message):
        self._git('add', '--', *paths)
        if self._git('diff', '--cached', '--quiet', check=False).returncode == 0:
            return False
        self._git('commit', '-m', message)
        return True

    def push(self):
        """Best effort: progress reporting must never stop a campaign. Returns an error string or None."""
        for _ in range(2):
            if self._git('push', 'origin', 'HEAD:main', check=False).returncode == 0:
                return None
            self._git('pull', '--rebase', 'origin', 'main', check=False)
        return 'push_failed'


def run_command(command, root=ROOT):
    return subprocess.run(command, cwd=root).returncode


def py(*args):
    return [sys.executable, '-B', '-X', 'utf8', *args]


def approve(by, root=ROOT, repo=None):
    spec = load_spec(root)
    exp = adapter(spec)
    out = campaign_dir(spec, root)
    path = out / 'campaign-approval.json'
    if path.exists():
        raise ValueError('campaign_approval_exists')
    out.mkdir(parents=True, exist_ok=True)
    approval = {'campaign_id': spec['campaign_id'], 'approved_by': by, 'approved_utc': utc(),
                'spec_sha256': sha(Path(root) / SPEC), 'card_sha256': sha(Path(root) / exp.CFG['card']),
                'max_sessions': spec['max_sessions'], 'probe_first': spec['probe'],
                'limits': exp.CFG['limits'], 'source_sha256': frozen_sources(spec, root),
                'scope': ('Owner approval for up to max_sessions bounded sessions of this frozen card, run one after '
                          'another by scripts/campaign.py. Each session still passes its own prepare, verify and '
                          'preflight; the runner stops on anything but a clean time_budget_exhausted.')}
    save(path, approval)
    return approval


def verify_approval(spec, root=ROOT, repo=None):
    repo = repo or Repo(root)
    path = campaign_dir(spec, root) / 'campaign-approval.json'
    if not path.exists():
        raise ValueError('campaign_not_approved')
    approval = read(path)
    if repo.committed_sha(rel(root, path)) != sha(path):
        raise ValueError('campaign_approval_not_committed')
    current = frozen_sources(spec, root)
    if approval['source_sha256'] != current or approval['spec_sha256'] != sha(Path(root) / SPEC):
        changed = sorted(n for n in set(current) | set(approval['source_sha256'])
                         if current.get(n) != approval['source_sha256'].get(n))
        raise ValueError('frozen_sources_changed_since_approval:' + ','.join(changed))
    return approval, sha(path)


def session_status(exp, k, root=ROOT):
    """What a session directory says about how it ended, from its own journals only."""
    run = exp.session_dir(k, root)
    if (run / 'decision-freeze.json').exists():
        seal = read(run / 'decision-freeze.json')
        return DONE if seal.get('schedule_complete') else seal['status']
    if (run / 'failure.json').exists():
        return 'failure:' + str(read(run / 'failure.json').get('type'))
    if exp.started(run):
        return 'open_without_closing_record'
    if (run / 'progress.json').exists() and read(run / 'progress.json').get('status') == 'deferred_insufficient_vram':
        return 'deferred_insufficient_vram'
    if (run / 'refusals.jsonl').exists():
        return 'refused_before_start:' + rows(run / 'refusals.jsonl')[-1]['error']
    if (run / 'plan.json').exists():
        return 'prepared'
    return 'absent'


def run(root=ROOT, repo=None, command=run_command, max_sessions=None):
    root = Path(root)
    spec = load_spec(root)
    exp = adapter(spec)
    repo = repo or Repo(root)
    approval, approval_sha = verify_approval(spec, root, repo)
    out = campaign_dir(spec, root)
    log_path = out / 'campaign-log.jsonl'
    limit = min(max_sessions or approval['max_sessions'], approval['max_sessions'], exp.CFG['limits']['max_sessions'])

    def log(step, **fields):
        append(log_path, dict(fields, step=step, time_utc=utc(), pid=os.getpid()))

    def publish(paths, message):
        repo.commit([rel(root, p) for p in paths] + [rel(root, log_path)], message)
        error = repo.push()
        if error:
            log('push_failed', note='local commit kept; push by hand later')

    def stop(reason, **fields):
        log('stop', reason=reason, **fields)
        publish([], 'Campaign %s stopped: %s' % (spec['campaign_id'], reason))
        return dict(fields, reason=reason)

    if (out / 'campaign.lock').exists():
        raise ValueError('campaign_lock_exists: check that no runner is alive, then release-lock --by NAME')
    with (out / 'campaign.lock').open('x') as stream:
        stream.write(str(os.getpid()))
    started_utc = utc()
    try:
        log('start', approval_sha256=approval_sha, max_sessions=limit)
        if spec['probe']:
            found = exp.probe_dir(root) / 'probe.json'
            if not found.exists():
                log('probe_start')
                code = command(py('scripts/' + spec['generator'], 'probe'), root)
                log('probe_end', exit_code=code)
                if exp.probe_dir(root).exists():
                    publish([exp.probe_dir(root)], 'Campaign %s probe' % spec['campaign_id'])
            if not found.exists() or read(found).get('ready') is not True:
                return stop('probe_not_ready')
        for k in range(1, limit + 1):
            if (out / 'STOP.json').exists() and read(out / 'STOP.json')['requested_utc'] > started_utc:
                return stop('owner_stop_requested', session=k)
            run_dir = exp.session_dir(k, root)
            status = session_status(exp, k, root)
            if status == DONE:
                return stop('schedule_complete', session=k, done=True)
            if status == CONTINUE:
                continue
            if status not in ('absent', 'prepared', 'deferred_insufficient_vram') and not status.startswith('refused'):
                return stop('session_needs_owner', session=k, status=status)
            if not (run_dir / 'plan.json').exists():
                exp.prepare(k, root)
            if not (run_dir / 'method-review.json').exists():
                exp.approve(k, approval['approved_by'], root, basis={'campaign_approval_sha256': approval_sha})
            publish([run_dir], 'Campaign %s: prepare session %d' % (spec['campaign_id'], k))
            report = exp.preflight(k, root=root)
            log('preflight', session=k, ready=report['ready'],
                report={key: value for key, value in report.items() if key != 'first_new_call'})
            if not report['ready']:
                return stop('preflight_not_ready', session=k)
            log('generate_start', session=k)
            code = command(py('scripts/launch_bounded.py', '--run-dir', rel(root, run_dir), '--',
                              *py('scripts/' + spec['generator'], 'generate', '--session', str(k))), root)
            status = session_status(exp, k, root)
            log('generate_end', session=k, exit_code=code, status=status)
            publish([run_dir], 'Campaign %s: session %d %s' % (spec['campaign_id'], k, status))
            if status == DONE:
                return stop('schedule_complete', session=k, done=True)
            if status != CONTINUE:
                return stop('session_needs_owner', session=k, status=status)
        return stop('max_sessions_reached', session=limit)
    finally:
        (out / 'campaign.lock').unlink()


def status(root=ROOT):
    spec = load_spec(root)
    exp = adapter(spec)
    out = campaign_dir(spec, root)
    probe = exp.probe_dir(root) / 'probe.json'
    return {'campaign_id': spec['campaign_id'],
            'approved': (out / 'campaign-approval.json').exists(),
            'runner_lock': (out / 'campaign.lock').exists(),
            'last_stop_request': read(out / 'STOP.json') if (out / 'STOP.json').exists() else None,
            'probe_ready': probe.exists() and read(probe).get('ready') is True,
            'sessions': {k: session_status(exp, k, root) for k in range(1, spec['max_sessions'] + 1)},
            'last_log': rows(out / 'campaign-log.jsonl')[-3:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('operation', choices=['approve', 'run', 'status', 'stop', 'release-lock'])
    parser.add_argument('--by')
    parser.add_argument('--max-sessions', type=int)
    args = parser.parse_args()
    spec = load_spec()
    out = campaign_dir(spec)
    if args.operation in ('approve', 'release-lock') and not args.by:
        parser.error(args.operation + ' needs --by')
    if args.operation == 'approve':
        print(json.dumps(approve(args.by), indent=2))
    elif args.operation == 'run':
        print(json.dumps(run(max_sessions=args.max_sessions), indent=2))
    elif args.operation == 'status':
        print(json.dumps(status(), indent=2))
    elif args.operation == 'stop':
        out.mkdir(parents=True, exist_ok=True)
        save(out / 'STOP.json', {'requested_utc': utc()})
        print('The runner stops before its next session; the current session finishes normally.')
    else:
        lock = out / 'campaign.lock'
        if not lock.exists():
            raise SystemExit('no lock')
        append(out / 'campaign-log.jsonl', {'step': 'lock_released', 'by': args.by, 'time_utc': utc(),
                                            'stale_pid': lock.read_text()})
        lock.unlink()
        print('lock released')


if __name__ == '__main__':
    main()
