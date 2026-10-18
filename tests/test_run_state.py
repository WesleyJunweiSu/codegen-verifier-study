"""Literal contracts for interruption classification; no model or task execution."""
import json
from pathlib import Path
import tempfile
import unittest

import run_state
from verifier_study.journal import append, save


def literal_run(root, name='literal-run', records=2, active=True, sealed=False, failure=False):
    run = Path(root) / 'runs' / name
    run.mkdir(parents=True)
    schedule = [{'task_id': 'literal/%d' % i, 'arm': 'filler' if i % 2 else 'empty', 'seed': 7 + i, 'max_new_tokens': 8} for i in range(5)]
    save(run / 'plan.json', {'schedule': schedule, 'source_sha256': {}})
    for call in schedule[:records]:
        append(run / 'generations.jsonl', dict(call, input_tokens=3, output_tokens=2, wall_seconds=0.5))
    if active:
        save(run / 'active-call.json', dict(schedule[records], input_tokens=3, input_ids_sha256='x' * 64, started_utc='2026-10-17T15:03:22+00:00'))
        save(run / 'session-active.json', {'pid': 1, 'started_utc': '2026-10-17T13:11:10+00:00',
                                           'absolute_deadline_utc': '2026-10-17T17:11:10+00:00', 'source_commit': 'a' * 40})
        (run / 'execution.lock').write_text('1')
    if sealed:
        save(run / 'decision-freeze.json', {'status': 'complete'})
    if failure:
        save(run / 'failure.json', {'type': 'literal'})
    return run, schedule


class RunStateTests(unittest.TestCase):
    def test_complete_lost_and_never_started_are_separated(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, schedule = literal_run(tmp)
            result = run_state.classify(run, root=tmp)
            evidence = result['evidence']
            self.assertEqual(evidence['observed_state'], 'session_open_unsealed')
            self.assertEqual(evidence['schedule'], {'planned': 5, 'complete': 2, 'attempted_lost': 1, 'never_started': 2})
            lost = evidence['calls']['attempted_lost'][0]
            self.assertEqual((lost['index'], lost['task_id'], lost['output_token_bounds'], lost['runtime_seconds']), (2, 'literal/2', [0, 8], None))
            self.assertEqual([c['index'] for c in evidence['calls']['never_started']], [3, 4])
            self.assertEqual(evidence['recorded_cost']['output_tokens'], 4)
            self.assertEqual(evidence['lost_cost'], [{'input_tokens': 3, 'output_token_bounds': [0, 8], 'runtime_seconds': None}])
            self.assertEqual({f['path'].split('/')[-1] for f in evidence['evidence_files']},
                             {'plan.json', 'generations.jsonl', 'active-call.json', 'session-active.json', 'execution.lock'})
            self.assertTrue(result['observation']['deadline_expired'])
            self.assertEqual(result['observation']['process_liveness'], 'NOT_VERIFIED_no_host_check')
            self.assertIsNone(result['observation']['heartbeat_stale'])

    def test_evidence_is_deterministic_and_observation_is_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, _ = literal_run(tmp)
            first = run_state.classify(run, root=tmp)
            second = run_state.classify(run, root=tmp)
            self.assertEqual(first['evidence'], second['evidence'])
            self.assertIn('observed_utc', first['observation'])

    def test_misaligned_records_and_sealed_runs_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, schedule = literal_run(tmp, records=0, active=False)
            append(run / 'generations.jsonl', dict(schedule[1], input_tokens=3, output_tokens=2, wall_seconds=0.5))
            with self.assertRaisesRegex(ValueError, 'row_schedule_mismatch'):
                run_state.classify(run, root=tmp)
        with tempfile.TemporaryDirectory() as tmp:
            run, _ = literal_run(tmp, active=False, sealed=True)
            self.assertEqual(run_state.classify(run, root=tmp)['evidence']['observed_state'], 'sealed')
            with self.assertRaisesRegex(ValueError, 'run_already_sealed'):
                run_state.write_interruption_seal(run, root=tmp)
        with tempfile.TemporaryDirectory() as tmp:
            run, _ = literal_run(tmp, active=False, failure=True)
            self.assertEqual(run_state.classify(run, root=tmp)['evidence']['observed_state'], 'failed_recorded')

    def test_write_never_touches_original_journals_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, _ = literal_run(tmp)
            before = {p.name: p.read_bytes() for p in run.iterdir() if p.is_file()}
            target, result = run_state.write_interruption_seal(run, root=tmp)
            self.assertEqual(target, run / 'recovery-01' / 'interruption-seal.json')
            self.assertEqual(json.loads(target.read_text())['evidence'], result['evidence'])
            self.assertEqual({p.name: p.read_bytes() for p in run.iterdir() if p.is_file()}, before)
            with self.assertRaisesRegex(ValueError, 'no_overwrite'):
                run_state.write_interruption_seal(run, root=tmp)
            # The recovery directory is excluded from the evidence hashes, so re-classifying stays stable.
            self.assertEqual(run_state.classify(run, root=tmp)['evidence'], result['evidence'])

    def test_stale_heartbeat_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            run, _ = literal_run(tmp)
            save(run / 'heartbeat.json', {'pid': 1, 'time_utc': '2026-10-17T15:00:00+00:00', 'session_seconds': 1.0})
            self.assertTrue(run_state.classify(run, root=tmp)['observation']['heartbeat_stale'])


if __name__ == '__main__':
    unittest.main()
