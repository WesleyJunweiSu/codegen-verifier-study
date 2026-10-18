"""Reusable bounded generation session: lock, journals, watchdogs, heartbeat, seal.

A generator supplies the schedule and one `call` function; this class owns every
journal file so that interruption classification (scripts/run_state.py) works the
same for every run. It never calls a model itself and never retries a call.

Journal files inside the run directory:
  execution.lock, session-active.json, active-call.json, heartbeat.json,
  generations.jsonl, progress.json, failure.json, sessions.jsonl, decision-freeze.json
"""
from __future__ import annotations

import os
from pathlib import Path
import threading
import time

from .journal import append, read, rows, save, sha, utc

RESTART_GUARDS = ('execution.lock', 'session-active.json', 'active-call.json', 'failure.json',
                  'generations.jsonl', 'sessions.jsonl', 'decision-freeze.json')


class Deadline:
    """Soft stop object a generation backend can poll from a StoppingCriteria."""

    def __init__(self, soft_seconds):
        self.began = time.monotonic()
        self.soft_seconds = soft_seconds
        self.reached = False

    def __call__(self, *args, **kwargs):
        self.reached = time.monotonic() - self.began >= self.soft_seconds
        return self.reached

    def elapsed(self):
        return time.monotonic() - self.began


class BoundedSession:
    def __init__(self, run_dir, session_seconds, closing_reserve_seconds, call_soft_seconds,
                 call_grace_seconds, source_commit, heartbeat_seconds=15, exit=os._exit):
        self.dir = Path(run_dir)
        self.limit = session_seconds
        self.reserve = closing_reserve_seconds
        self.soft = call_soft_seconds
        self.grace = call_grace_seconds
        self.source_commit = source_commit
        self.heartbeat_seconds = heartbeat_seconds
        self._exit = exit
        self.records = []
        self.status = 'failed'
        self._stop = threading.Event()
        self._timers = []

    # ---- lifecycle -------------------------------------------------------
    def start(self):
        for name in RESTART_GUARDS:
            if (self.dir / name).exists():
                raise ValueError('no_automatic_restart:' + name)
        self.dir.mkdir(parents=True, exist_ok=True)
        with (self.dir / 'execution.lock').open('x') as stream:
            stream.write(str(os.getpid()))
        self.tick = time.monotonic()
        self.started_utc = utc()
        from datetime import datetime, timedelta
        deadline = datetime.fromisoformat(self.started_utc) + timedelta(seconds=self.limit)
        self.session = {'pid': os.getpid(), 'started_utc': self.started_utc,
                        'absolute_deadline_utc': deadline.isoformat(), 'source_commit': self.source_commit,
                        'session_seconds': self.limit, 'closing_reserve_seconds': self.reserve}
        save(self.dir / 'session-active.json', self.session)
        self._timer(self.limit, 'AbsoluteSessionDeadline')
        beat = threading.Thread(target=self._heartbeat, daemon=True)
        beat.start()
        self._heartbeat_once()
        return self

    def elapsed(self):
        return time.monotonic() - self.tick

    def remaining(self):
        return self.limit - self.elapsed()

    def should_stop(self):
        return self.remaining() <= self.reserve

    # ---- one bounded call -------------------------------------------------
    def call(self, call, input_tokens, input_ids_sha256, run):
        """Journal intent, run `run(deadline) -> record`, journal result. No retry."""
        if self.should_stop():
            raise ValueError('closing_reserve_reached')
        save(self.dir / 'active-call.json', dict(call, input_tokens=input_tokens,
                                                  input_ids_sha256=input_ids_sha256, started_utc=utc()))
        soft = min(self.soft, self.remaining() - self.reserve)
        deadline = Deadline(soft)
        timer = self._timer(min(soft + self.grace, self.remaining()), 'CallHardDeadline')
        try:
            record = run(deadline)
        finally:
            timer.cancel()
        record = dict(call, **record, input_tokens=input_tokens, input_ids_sha256=input_ids_sha256,
                      wall_seconds=deadline.elapsed(), soft_time_limit_reached=deadline.reached)
        return record

    def record(self, record, validate=None, progress=None):
        if validate:
            validate(self.records + [record])
        append(self.dir / 'generations.jsonl', record)
        self.records.append(record)
        (self.dir / 'active-call.json').unlink()
        save(self.dir / 'progress.json', {'status': 'running', 'new_calls': len(self.records),
            'output_tokens': sum(r.get('output_tokens', 0) for r in self.records),
            'session_seconds': self.elapsed(), 'absolute_deadline_utc': self.session['absolute_deadline_utc'],
            **(progress or {})})

    # ---- failure / close ----------------------------------------------------
    def fail(self, exc):
        save(self.dir / 'failure.json', {'type': type(exc).__name__ if isinstance(exc, BaseException) else str(exc),
                                         'time_utc': utc(), 'wall_seconds': self.elapsed(), 'retry': 'No automatic retry'})

    def close(self, status, seal=None):
        """Write the closed session record, release the lock, then publish the seal."""
        self.status = status
        self._stop.set()
        for timer in self._timers:
            timer.cancel()
        finished = utc()
        if self.elapsed() > self.limit:
            save(self.dir / 'failure.json', {'type': 'FinalizationDeadline', 'time_utc': finished, 'retry': 'No automatic retry'})
            raise ValueError('absolute_finalization_deadline')
        append(self.dir / 'sessions.jsonl', dict(self.session, status=status, wall_seconds=self.elapsed(),
                                                  generation_finished_utc=finished, ended_utc=utc()))
        for name in ('session-active.json', 'execution.lock', 'heartbeat.json'):
            if (self.dir / name).exists():
                (self.dir / name).unlink()
        if seal is not None:
            seal = dict(seal, status=status, time_utc=utc(), new_calls=len(self.records),
                        new_output_tokens=sum(r.get('output_tokens', 0) for r in self.records),
                        generation_sha256=sha(self.dir / 'generations.jsonl') if self.records else None)
            save(self.dir / 'decision-freeze.json', seal)
            save(self.dir / 'progress.json', seal)
        return seal

    # ---- internals ----------------------------------------------------------
    def _timer(self, seconds, kind):
        timer = threading.Timer(max(0.0, seconds), self._hard, args=(kind,))
        timer.daemon = True
        timer.start()
        self._timers.append(timer)
        return timer

    def _hard(self, kind):
        save(self.dir / 'failure.json', {'type': kind, 'time_utc': utc(), 'wall_seconds': self.elapsed(),
            'interrupted_cost': 'Input charged by active-call; output unknown up to max_new_tokens; no automatic retry'})
        self._exit(124)

    def _heartbeat_once(self):
        save(self.dir / 'heartbeat.json', {'pid': os.getpid(), 'time_utc': utc(), 'session_seconds': self.elapsed(),
                                           'calls_recorded': len(self.records), 'interval_seconds': self.heartbeat_seconds})

    def _heartbeat(self):
        while not self._stop.wait(self.heartbeat_seconds):
            try:
                self._heartbeat_once()
            except OSError:
                pass


def observed_state(run_dir):
    """Cheap state label for callers that do not need the full classification."""
    run_dir = Path(run_dir)
    if (run_dir / 'decision-freeze.json').exists():
        return 'sealed'
    if (run_dir / 'failure.json').exists():
        return 'failed_recorded'
    if (run_dir / 'session-active.json').exists():
        return 'session_open_unsealed'
    return 'not_started' if not rows(run_dir / 'generations.jsonl') else 'records_without_session'
