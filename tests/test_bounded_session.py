"""Contracts for the shared bounded session kernel with a fake backend; no GPU."""
import json
from pathlib import Path
import tempfile
import unittest

from verifier_study.bounded_session import BoundedSession, observed_state
from verifier_study.journal import rows, save
import run_state


def session(tmp, **overrides):
    options = dict(session_seconds=60, closing_reserve_seconds=1, call_soft_seconds=5, call_grace_seconds=1,
                   source_commit='a' * 40, heartbeat_seconds=1, exit=lambda code: (_ for _ in ()).throw(SystemExit(code)))
    options.update(overrides)
    return BoundedSession(Path(tmp) / 'run', **options)


class BoundedSessionTests(unittest.TestCase):
    def test_journals_cover_every_phase_and_seal_binds_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = session(tmp).start()
            run = s.dir
            self.assertTrue((run / 'execution.lock').exists() and (run / 'session-active.json').exists() and (run / 'heartbeat.json').exists())
            self.assertEqual(observed_state(run), 'session_open_unsealed')
            call = {'task_id': 'literal/0', 'arm': 'empty', 'seed': 1, 'max_new_tokens': 4}
            save(run / 'plan.json', {'schedule': [call, dict(call, arm='filler')]})
            record = s.call(call, 3, 'x' * 64, lambda deadline: {'output_ids': [5, 6], 'output_tokens': 2, 'raw_output': 'ok'})
            self.assertTrue((run / 'active-call.json').exists())
            seen = []
            s.record(record, validate=lambda rs: seen.append(len(rs)))
            self.assertEqual(seen, [1])
            self.assertFalse((run / 'active-call.json').exists())
            self.assertEqual(rows(run / 'generations.jsonl')[0]['task_id'], 'literal/0')
            self.assertEqual(json.loads((run / 'progress.json').read_text())['new_calls'], 1)
            seal = s.close('complete', seal={'plan_sha256': 'p'})
            self.assertEqual((seal['status'], seal['new_calls'], seal['new_output_tokens']), ('complete', 1, 2))
            self.assertEqual(observed_state(run), 'sealed')
            self.assertFalse((run / 'execution.lock').exists() or (run / 'session-active.json').exists() or (run / 'heartbeat.json').exists())
            closed = rows(run / 'sessions.jsonl')
            self.assertEqual(len(closed), 1)
            self.assertEqual(closed[0]['status'], 'complete')
            # The generic classifier reads the same files.
            self.assertEqual(run_state.classify(run, root=tmp)['evidence']['observed_state'], 'sealed')

    def test_restart_guards_and_failure_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = session(tmp).start()
            with self.assertRaisesRegex(ValueError, 'no_automatic_restart:execution.lock'):
                session(tmp).start()
            try:
                raise RuntimeError('literal backend failure')
            except RuntimeError as exc:
                s.fail(exc)
            self.assertEqual(json.loads((s.dir / 'failure.json').read_text())['type'], 'RuntimeError')
            self.assertEqual(observed_state(s.dir), 'failed_recorded')

    def test_interrupted_session_leaves_classifiable_journals(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = session(tmp).start()
            call = {'task_id': 'literal/0', 'arm': 'empty', 'seed': 1, 'max_new_tokens': 4}
            save(s.dir / 'plan.json', {'schedule': [call, dict(call, arm='filler')]})
            with self.assertRaises(ZeroDivisionError):
                s.call(call, 3, 'x' * 64, lambda deadline: 1 / 0)
            # Process "dies" here: no close(). The journals describe the loss exactly.
            s._stop.set()
            evidence = run_state.classify(s.dir, root=tmp)['evidence']
            self.assertEqual(evidence['observed_state'], 'session_open_unsealed')
            self.assertEqual(evidence['schedule'], {'planned': 2, 'complete': 0, 'attempted_lost': 1, 'never_started': 1})
            self.assertEqual(evidence['lost_cost'], [{'input_tokens': 3, 'output_token_bounds': [0, 4], 'runtime_seconds': None}])

    def test_hard_deadline_writes_failure_and_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            codes = []
            s = session(tmp, exit=codes.append).start()
            s._hard('CallHardDeadline')
            self.assertEqual(codes, [124])
            self.assertEqual(json.loads((s.dir / 'failure.json').read_text())['type'], 'CallHardDeadline')
            s._stop.set()

    def test_closing_reserve_refuses_new_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = session(tmp, session_seconds=1, closing_reserve_seconds=5).start()
            self.assertTrue(s.should_stop())
            with self.assertRaisesRegex(ValueError, 'closing_reserve_reached'):
                s.call({'task_id': 't'}, 1, 'x', lambda d: {})
            s._stop.set()


if __name__ == '__main__':
    unittest.main()
