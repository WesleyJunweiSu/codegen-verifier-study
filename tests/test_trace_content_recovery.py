"""Literal contracts for the reviewed interrupted partial seal; no model or task execution."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import trace_content_recovery as recovery
from verifier_study.answer_budget import answer_seed
from verifier_study.bigcode_budget import digest, extract_and_gate
from verifier_study.journal import append, save, sha
from verifier_study.trace_content import schedule

RAW = 'def solve():\n    return 1\n'


def literal_run(tmp):
    """Two tasks, four scheduled calls; one saved, one lost, two never started."""
    out = Path(tmp) / 'runs' / recovery.RUN_ID
    out.mkdir(parents=True)
    ids = ['literal/0', 'literal/1']
    calls = schedule(ids)
    plan = {'task_ids': ids, 'schedule': calls, 'max_new_output_tokens': 98304, 'model': 'literal-model',
            'sampling': {'eos_token_id': [99]}, 'source_sha256': {}, 'parent_bindings': {}}
    inputs = {(tid, arm): {'input_ids': [1, 2, 9], 'input_ids_sha256': digest([1, 2, 9]), 'selection_prefix': '<think>\n</think>\n\n',
                           'prelude': '', 'entry_point': 'solve'} for tid in ids for arm in ('filler', 'empty')}
    anchors = [{'task_id': tid, 'decision': {'task_id': tid, 'arm': 'saved_prefix', 'code': None, 'generation_complete': True,
                                             'selection': None, 'source': 'parent_cache'}} for tid in ids]
    first = calls[0]
    inp = inputs[first['task_id'], first['arm']]
    row = dict(first, model='literal-model', input_ids_sha256=inp['input_ids_sha256'], input_tokens=3, output_ids=[5, 99], output_tokens=2,
               raw_output=RAW, wall_seconds=1.5, cap_hit=False, eos_seen=True, soft_time_limit_reached=False,
               selection=extract_and_gate(inp['selection_prefix'] + RAW, 'reasoning', '', 'solve'))
    save(out / 'plan.json', plan)
    save(out / 'inputs.json', [])
    save(out / 'cached-anchors.json', anchors)
    save(out / 'method-review.json', {'plan_sha256': sha(out / 'plan.json'), 'generation_ready': True})
    save(out / 'progress.json', {'status': 'running', 'session_seconds': 123.0})
    append(out / 'generations.jsonl', row)
    save(out / 'active-call.json', dict(calls[1], input_tokens=3, input_ids_sha256=inputs[calls[1]['task_id'], calls[1]['arm']]['input_ids_sha256'],
                                        started_utc='2026-10-17T15:03:22+00:00'))
    save(out / 'session-active.json', {'pid': 47256, 'started_utc': '2026-10-17T13:11:10.307393+00:00',
                                       'absolute_deadline_utc': '2026-10-17T17:11:10.307393+00:00', 'source_commit': 'a' * 40})
    (out / 'execution.lock').write_text('47256')
    return out, plan, inputs, anchors


class TraceContentRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out, self.plan, self.inputs, self.anchors = literal_run(self.tmp.name)
        self.patches = [patch.object(recovery, 'ROOT', Path(self.tmp.name)), patch.object(recovery, 'OUT', self.out),
                        patch.object(recovery, 'REC', self.out / 'recovery-01'),
                        patch.object(recovery, '_verified_plan', lambda committed: (self.plan, self.inputs, self.anchors))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def approve(self):
        path = self.out / 'recovery-01' / 'recovery-review.json'
        review = json.loads(path.read_text())
        review.update(status=recovery.REVIEWED, reviewer='literal reviewer', user_authorization='literal authorization')
        save(path, review)

    def test_propose_writes_only_new_files_and_refuses_seal_until_reviewed(self):
        before = {p.name: p.read_bytes() for p in self.out.iterdir() if p.is_file()}
        review = recovery.propose()
        self.assertEqual(review['status'], recovery.PROPOSED)
        self.assertEqual((review['completed_calls'], review['attempted_lost_calls'], review['never_started_calls']), (1, 1, 2))
        self.assertEqual(review['lost_call']['task_id'], self.plan['schedule'][1]['task_id'])
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir() if p.is_file()}, before)
        self.assertEqual(sorted(p.name for p in (self.out / 'recovery-01').iterdir()), ['interruption-seal.json', 'recovery-review.json'])
        recovery.verify_review(require_committed=False)
        with self.assertRaisesRegex(ValueError, 'review_not_approved'):
            recovery.seal(require_committed=False)
        with self.assertRaisesRegex(ValueError, 'review_exists_no_overwrite'):
            recovery.propose()

    def test_seal_marks_unreached_calls_missing_and_audit_round_trips(self):
        recovery.propose()
        self.approve()
        freeze = recovery.seal(require_committed=False)
        self.assertEqual((freeze['status'], freeze['new_calls'], freeze['attempted_lost_calls'], freeze['never_started_calls']), ('interrupted_partial', 1, 1, 2))
        chosen = json.loads((self.out / 'recovery-01' / 'selected-decisions.json').read_text())
        self.assertEqual(len(chosen), 6)
        missing = [d for d in chosen if d['source'] == 'missing']
        self.assertEqual(len(missing), 3)
        self.assertTrue(all(d['code'] is None and d['generation_complete'] is False for d in missing))
        verified = recovery.audit_interrupted_seal(require_committed=False)
        self.assertEqual(verified['mode'], 'interrupted_partial')
        self.assertIsNone(verified['session']['wall_seconds'])
        self.assertEqual(verified['session']['last_recorded_session_seconds'], 123.0)
        self.assertFalse(verified['tokenizer_replay_verified'])
        with self.assertRaisesRegex(ValueError, 'already_sealed'):
            recovery.seal(require_committed=False)

    def test_any_change_to_original_evidence_or_review_is_refused(self):
        recovery.propose()
        self.approve()
        recovery.seal(require_committed=False)
        (self.out / 'active-call.json').write_text('{"task_id": "edited"}')
        with self.assertRaisesRegex(ValueError, 'changed:'):
            recovery.audit_interrupted_seal(require_committed=False)

    def test_faked_normal_seal_or_budget_reset_is_refused(self):
        recovery.propose()
        self.approve()
        path = self.out / 'recovery-01' / 'recovery-review.json'
        review = json.loads(path.read_text())
        review['absolute_deadline_utc'] = '2026-10-18T17:11:10.307393+00:00'
        save(path, review)
        with self.assertRaisesRegex(ValueError, 'budget_reset'):
            recovery.seal(require_committed=False)
        review['absolute_deadline_utc'] = '2026-10-17T17:11:10.307393+00:00'
        review['automatic_retries'] = 1
        save(path, review)
        with self.assertRaisesRegex(ValueError, 'recovery_policy_changed'):
            recovery.seal(require_committed=False)
        review['automatic_retries'] = 0
        save(path, review)
        save(self.out / 'decision-freeze.json', {'status': 'complete'})
        with self.assertRaisesRegex(ValueError, 'original_run_not_interrupted'):
            recovery.seal(require_committed=False)

    def test_scoring_entry_falls_back_to_reviewed_partial_seal(self):
        import trace_content_score as score
        recovery.propose()
        self.approve()
        recovery.seal(require_committed=False)
        with patch('trace_content.audit_seal', side_effect=ValueError('generation_not_sealed')), patch.object(score, 'ROOT', Path(self.tmp.name)):
            verified = score.verify_generation(Path(self.tmp.name))
        self.assertEqual(verified['mode'], 'interrupted_partial')
        with patch('trace_content.audit_seal', side_effect=ValueError('seal_status')), patch.object(score, 'ROOT', Path(self.tmp.name)):
            with self.assertRaisesRegex(ValueError, 'seal_status'):
                score.verify_generation(Path(self.tmp.name))

    def test_sealed_audit_tolerates_helper_owned_writes_but_not_evidence_edits(self):
        """After the seal the completion helper rewrites its own status files; the seal must survive that."""
        (self.out / 'completion').mkdir()
        save(self.out / 'completion' / 'status.json', {'status': 'waiting_for_existing_generation_seal'})
        save(self.out / 'continuation-state.json', {'status': 'waiting_for_existing_generation_seal'})
        recovery.propose()
        self.approve()
        recovery.seal(require_committed=False)
        save(self.out / 'completion' / 'status.json', {'status': 'generation_sealed'})
        save(self.out / 'completion' / 'restart-01.json', {'pid': 1})
        save(self.out / 'continuation-state.json', {'status': 'generation_sealed'})
        (self.out / 'score-inputs').mkdir()
        save(self.out / 'score-inputs' / 'manifest.json', {'batches': 4})
        verified = recovery.audit_interrupted_seal(require_committed=False)
        self.assertNotIn(recovery.rel(recovery.ROOT, self.out / 'continuation-state.json'), verified['bindings'])
        recovery.verify_review(require_committed=False, sealed=True)
        with self.assertRaisesRegex(ValueError, 'changed:.*completion/status.json'):
            recovery.verify_review(require_committed=False)  # pre-seal strictness is unchanged
        save(self.out / 'progress.json', {'status': 'running', 'session_seconds': 999.0})
        with self.assertRaisesRegex(ValueError, 'changed:'):
            recovery.audit_interrupted_seal(require_committed=False)


if __name__ == '__main__':
    unittest.main()
