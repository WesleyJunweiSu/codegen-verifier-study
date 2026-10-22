#!/usr/bin/env python3
"""Unattended multi-session campaign on the Windows host, under one owner approval.

A campaign is the owner-approved sequence probe -> session 1 -> session 2 -> ... of one frozen
experiment (configs/campaign-*.json names it and its adapter module). The runner never retries,
never restarts a session that left a journal, never lowers a guard and never changes a frozen
source. It stops and waits for the owner on anything but a clean `time_budget_exhausted`.

approve --by NAME   The owner's one signature: binds the campaign spec, the card, the experiment
                    config and every frozen source hash. Commit and push it before `run`.
run                 Wrap in keep_awake: `python -B -X utf8 scripts/keep_awake.py -- python -B -X utf8
                    scripts/campaign.py run`. Per session: re-check the approval, prepare, derived
                    method review, commit, preflight, re-check, generate through launch_bounded, commit.
                    After every step the host's commits are pushed to the spec's progress branch,
                    which only the host writes, so the project can watch without anyone pasting
                    output. The runner never pulls, merges or rebases.
status              Read-only summary of the campaign log and every session directory.
stop                Ask a running campaign to stop before its next session (the current session
                    finishes normally). A later `run` ignores requests made before it started.
acknowledge --session K --by NAME   The owner has read how a closed session ended (failure, guard
                    stop, reviewed interruption) and lets the next `run` continue past it.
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

from verifier_study.journal import append, pid_alive, process_image, read, rel, rows, save, sha, utc  # noqa: E402

SPEC = 'configs/campaign-cap8192.json'
CONTINUE = 'time_budget_exhausted'
DONE = 'schedule_complete'
GIT_TIMEOUT = 120
GIT_ENV = {'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never'}  # never wait on a sign-in prompt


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
    """The host checkout. Commits only campaign and session directories. Never pulls, merges or rebases, so
    nothing from origin can reach the working tree while a campaign runs."""

    def __init__(self, root=ROOT):
        self.root = Path(root)

    def _git(self, *args, check=True, text=True):
        return subprocess.run(['git', '-c', 'safe.directory=' + self.root.as_posix(), *args], cwd=self.root,
                              capture_output=True, text=text, check=check, timeout=GIT_TIMEOUT,
                              env=dict(os.environ, **GIT_ENV))

    def committed_sha(self, name):
        """SHA256 of the file as committed at HEAD, or None when it is not committed."""
        import hashlib
        try:
            return hashlib.sha256(self._git('show', 'HEAD:' + name, text=False).stdout).hexdigest()
        except subprocess.CalledProcessError:
            return None

    def commit(self, paths, message):
        self._git('add', '--', *paths)
        if self._git('diff', '--cached', '--quiet', check=False).returncode == 0:
            return False
        self._git('commit', '-m', message)
        return True

    def push(self, branch):
        """Best effort, fast-forward only: progress reporting must never stop or change a campaign."""
        try:
            done = self._git('push', 'origin', 'HEAD:refs/heads/' + branch, check=False).returncode == 0
        except subprocess.TimeoutExpired:
            done = False
        return None if done else 'push_failed'


def run_command(command, root=ROOT):
    return subprocess.run(command, cwd=root).returncode


def py(*args):
    return [sys.executable, '-B', '-X', 'utf8', *args]


def approve(by, root=ROOT):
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


def check_plan(run_dir, approval):
    """A session plan may bind only sources whose bytes the campaign approval bound."""
    bound = read(run_dir / 'plan.json')['source_sha256']
    changed = sorted(n for n, h in bound.items() if approval['source_sha256'].get(n) != h)
    if changed:
        raise ValueError('plan_binds_unapproved_sources:' + ','.join(changed))


def acknowledged(spec, k, status, root=ROOT):
    """True when the owner acknowledged session k ending with exactly this status."""
    path = campaign_dir(spec, root) / ('session-%d-acknowledged.json' % k)
    return path.exists() and read(path).get('status') == status


def session_status(exp, k, root=ROOT):
    """What a session directory says about how it ended, from its own journals only. A failure record
    outranks a seal: a worker that sealed and then crashed is a failure."""
    run = exp.session_dir(k, root)
    if (run / 'failure.json').exists():
        return 'failure:' + str(read(run / 'failure.json').get('type'))
    if (run / 'decision-freeze.json').exists():
        seal = read(run / 'decision-freeze.json')
        return DONE if seal.get('schedule_complete') else seal['status']
    if exp.started(run):
        try:
            return 'interrupted_reviewed' if exp.closed_by(run) else 'open_without_closing_record'
        except ValueError as exc:
            return 'recovery_record_invalid:' + str(exc)
    if (run / 'progress.json').exists() and read(run / 'progress.json').get('status') == 'deferred_insufficient_vram':
        return 'deferred_insufficient_vram'
    if (run / 'refusals.jsonl').exists():
        return 'refused_before_start:' + rows(run / 'refusals.jsonl')[-1]['error']
    if (run / 'plan.json').exists():
        return 'prepared'
    return 'absent'


def run(root=ROOT, repo=None, command=run_command, through_session=None):
    """Probe, then sessions 1.. in order up to `through_session` (default: the approved maximum)."""
    root = Path(root)
    spec = load_spec(root)
    exp = adapter(spec)
    repo = repo or Repo(root)
    approval, approval_sha = verify_approval(spec, root, repo)
    out = campaign_dir(spec, root)
    log_path = out / 'campaign-log.jsonl'
    limit = min(approval['max_sessions'], exp.CFG['limits']['max_sessions'])
    if through_session is not None:
        limit = min(limit, through_session)

    def log(step, **fields):
        append(log_path, dict(fields, step=step, time_utc=utc(), pid=os.getpid()))

    def publish(paths, message):
        """Commit, then push to the progress branch; neither may stop the campaign."""
        try:
            repo.commit([rel(root, p) for p in paths] + [rel(root, log_path)], message)
        except Exception as exc:
            log('commit_failed', error=repr(exc)[:300])
            return
        if repo.push(spec['progress_branch']):
            log('push_failed', note='local commit kept; the next push carries it')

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
        log('start', approval_sha256=approval_sha, through_session=limit)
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
            if status == CONTINUE or acknowledged(spec, k, status, root):
                continue
            if status not in ('absent', 'prepared', 'deferred_insufficient_vram') and not status.startswith('refused'):
                return stop('session_needs_owner', session=k, status=status)
            verify_approval(spec, root, repo)
            if not (run_dir / 'plan.json').exists():
                exp.prepare(k, root)
            check_plan(run_dir, approval)
            if not (run_dir / 'method-review.json').exists():
                exp.approve(k, approval['approved_by'], root, basis={'campaign_approval_sha256': approval_sha})
            publish([run_dir], 'Campaign %s: prepare session %d' % (spec['campaign_id'], k))
            report = exp.preflight(k, root=root)
            log('preflight', session=k, ready=report['ready'],
                report={key: value for key, value in report.items() if key != 'first_new_call'})
            if not report['ready']:
                return stop('preflight_not_ready', session=k)
            verify_approval(spec, root, repo)
            check_plan(run_dir, approval)
            log('generate_start', session=k)
            code = command(py('scripts/launch_bounded.py', '--run-dir', rel(root, run_dir), '--',
                              *py('scripts/' + spec['generator'], 'generate', '--session', str(k))), root)
            status = session_status(exp, k, root)
            log('generate_end', session=k, exit_code=code, status=status)
            publish([run_dir], 'Campaign %s: session %d %s' % (spec['campaign_id'], k, status))
            if code != 0:
                return stop('session_needs_owner', session=k, status=status, exit_code=code)
            if status == DONE:
                return stop('schedule_complete', session=k, done=True)
            if status != CONTINUE:
                return stop('session_needs_owner', session=k, status=status)
        return stop('through_session_reached', session=limit)
    except Exception as exc:  # anything unexpected stops the campaign with a record, never a retry
        return stop('runner_error', error=(type(exc).__name__ + ': ' + str(exc))[:500])
    finally:
        (out / 'campaign.lock').unlink()


def acknowledge(k, by, root=ROOT):
    """The owner lets the runner continue past session k, which closed without a clean time_budget_exhausted."""
    spec = load_spec(root)
    exp = adapter(spec)
    run = exp.session_dir(k, root)
    status = session_status(exp, k, root)
    if status in (DONE, CONTINUE, 'absent', 'prepared') or not exp.closed_by(run):
        raise ValueError('nothing_to_acknowledge:' + status)
    record = {'session': k, 'status': status, 'closed_by': exp.closed_by(run), 'acknowledged_by': by,
              'time_utc': utc()}
    save(campaign_dir(spec, root) / ('session-%d-acknowledged.json' % k), record)
    return record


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
            'progress_branch': spec['progress_branch'],
            'last_log': rows(out / 'campaign-log.jsonl')[-3:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('operation', choices=['approve', 'run', 'status', 'stop', 'acknowledge', 'release-lock'])
    parser.add_argument('--by')
    parser.add_argument('--session', type=int)
    parser.add_argument('--through-session', type=int, help='highest session number this run may start')
    args = parser.parse_args()
    spec = load_spec()
    out = campaign_dir(spec)
    if args.operation in ('approve', 'acknowledge', 'release-lock') and not args.by:
        parser.error(args.operation + ' needs --by')
    if args.operation == 'acknowledge' and not args.session:
        parser.error('acknowledge needs --session')
    if args.operation == 'approve':
        print(json.dumps(approve(args.by), indent=2))
    elif args.operation == 'run':
        result = run(through_session=args.through_session)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result['reason'] == DONE else 2)
    elif args.operation == 'acknowledge':
        print(json.dumps(acknowledge(args.session, args.by), indent=2))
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
        pid = int(lock.read_text() or 0)
        image = process_image(pid) if pid_alive(pid) else None
        if pid_alive(pid) and (image is None or 'python' in image.lower()):
            raise SystemExit('runner pid %d may still be alive (%s); stop it first' % (pid, image))
        append(out / 'campaign-log.jsonl', {'step': 'lock_released', 'by': args.by, 'time_utc': utc(),
                                            'stale_pid': lock.read_text()})
        lock.unlink()
        print('lock released')


if __name__ == '__main__':
    main()
