"""Launch one worker command and make its disappearance observable.

Usage: python -B scripts/launch_bounded.py --run-dir runs/<id> -- <command...>

Writes launcher-observation.json when the child exits. If the child ends with a
non-zero code and left no failure.json, a failure record is written so that a
crash (as opposed to a host reboot) can no longer leave the journals at
`running`. The launcher never restarts or retries the child.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from verifier_study.journal import save, utc  # noqa: E402


def launch(run_dir, command, env=None):
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    started = utc()
    child = subprocess.Popen(command, cwd=ROOT, env=env or os.environ.copy())
    save(run_dir / 'launcher-active.json', {'launcher_pid': os.getpid(), 'worker_pid': child.pid,
                                            'command': command, 'started_utc': started})
    code = child.wait()
    observation = {'launcher_pid': os.getpid(), 'worker_pid': child.pid, 'command': command,
                   'started_utc': started, 'ended_utc': utc(), 'exit_code': code,
                   'failure_record_present': (run_dir / 'failure.json').exists(),
                   'seal_present': (run_dir / 'decision-freeze.json').exists()}
    if code != 0 and not observation['failure_record_present']:
        save(run_dir / 'failure.json', {'type': 'WorkerExitedWithoutRecord', 'exit_code': code,
                                        'time_utc': observation['ended_utc'], 'retry': 'No automatic retry'})
        observation['failure_record_written'] = True
    save(run_dir / 'launcher-observation.json', observation)
    (run_dir / 'launcher-active.json').unlink()
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = [c for c in args.command if c != '--']
    if not command:
        raise SystemExit('command required after --')
    raise SystemExit(launch(ROOT / args.run_dir if not Path(args.run_dir).is_absolute() else args.run_dir, command))


if __name__ == '__main__':
    main()
