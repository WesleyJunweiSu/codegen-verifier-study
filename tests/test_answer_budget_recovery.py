"""Literal, CPU-only recovery invariants; no model or task execution."""
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import answer_budget_recovery as recovery
from verifier_study.answer_budget import call_input, decisions, verify_rows
from verifier_study.bigcode_budget import digest


class AnswerBudgetRecoveryTests(unittest.TestCase):
    def fixture(self):
        # Exactly48 task identities,65 cached controls and127 planned calls.
        # Only the real interrupted identity is retained; every payload is literal.
        ids = [f'literal/{i}' for i in range(48)]
        ids[15] = 'BigCodeBench/509'
        calls, cached = [], []
        selection = {'eligible': True, 'reason': 'eligible',
                     'code': 'def solve():\n    return 1', 'thinking_complete': True}
        for index, tid in enumerate(ids):
            calls.extend({'task_id': tid, 'stage': stage, 'max_new_tokens': cap,
                          'seed': index + offset}
                         for offset, (stage, cap) in enumerate(
                             [('reserved_reason', 3072), ('reserved_answer', 1024)]))
            control = ('original' if index < 32 else 'no_trace') if 16 <= index < 47 else None
            if control:
                calls.append({'task_id': tid, 'stage': control,
                              'max_new_tokens': 4096, 'seed': 100 + index})
            for arm, stage in [('reasoning', 'original'), ('iid', 'no_trace')]:
                if stage != control:
                    cached.append({'task_id': tid, 'arm': arm,
                                   'selection': copy.deepcopy(selection)})
        plan = {'task_ids': ids, 'schedule': calls, 'close_id': 9,
                'forced_suffix': [9, 10], 'newlines': [10],
                'sampling': {'eos_token_id': [99]}, 'max_new_output_tokens': 323584,
                'config': {'cumulative_session_seconds': 28800},
                'source_sha256': {}, 'parent_bindings': {},
                'cache_sha256': 'literal-cache', 'parent_inputs_sha256': 'literal-inputs'}
        inputs = {(tid, arm): {'task_id': tid, 'arm': arm, 'input_ids': [1, 2],
                              'prelude': '', 'entry_point': 'solve'}
                  for tid in ids for arm in ['reasoning', 'iid']}
        first = self.make_rows(plan, inputs, calls[:31])
        active_ids, _ = call_input(calls[31], inputs, first, 9, [9, 10], [10], [99])
        active = dict(calls[31], input_tokens=len(active_ids),
                      input_ids_sha256=digest(active_ids))
        self.assertEqual((len(calls), len(cached)), (127, 65))
        self.assertEqual(sum(x['max_new_tokens'] for x in calls), 323584)
        return plan, inputs, cached, first, active

    def make_rows(self, plan, inputs, calls, previous=()):
        result = list(previous)
        for call in calls:
            ids, extra = call_input(call, inputs, result, plan['close_id'],
                                    plan['forced_suffix'], plan['newlines'],
                                    plan['sampling']['eos_token_id'])
            raw = '```python\ndef solve():\n    return 1\n```'
            if call['stage'] == 'original':
                raw = '</think>\n' + raw
            result.append(dict(call, input_tokens=len(ids), input_ids_sha256=digest(ids),
                               input_adaptation=extra, output_ids=[4], output_tokens=1,
                               raw_output=raw, wall_seconds=1))
        return result

    def test_only_lost_answer_is_removed_without_mutating_parent(self):
        p, ins, _, first, active = self.fixture()
        before = copy.deepcopy(p)
        ep = recovery.effective_plan(p, first, active, ins)
        self.assertEqual(p, before)
        self.assertEqual(ep['schedule'], p['schedule'][:31] + p['schedule'][32:])
        self.assertEqual(ep['max_new_output_tokens'] + 1024, p['max_new_output_tokens'])
        self.assertEqual(ep['schedule'][:31], p['schedule'][:31])

    def test_full_continuation_retains_all_decisions_and_one_unknown(self):
        p, ins, cached, first, active = self.fixture()
        ep = recovery.effective_plan(p, first, active, ins)
        combined = self.make_rows(ep, ins, ep['schedule'][31:], first)
        verify_rows(ep, ins, combined)
        selected = decisions(ep, ins, cached, combined, lambda _: '</think>\n')
        self.assertEqual(len(combined), 126)
        self.assertEqual(combined[:31], first)
        self.assertEqual(len(selected), 144)
        self.assertEqual(sum(d['source'] == 'parent_cache' for d in selected), 65)
        missing = [d for d in selected if not d['generation_complete']]
        self.assertEqual([(d['task_id'], d['arm']) for d in missing],
                         [('BigCodeBench/509', 'reserved')])
        self.assertIsNone(missing[0]['code'])
        self.assertEqual(missing[0]['source'], 'missing')

    def test_wrong_checkpoint_active_identity_and_input_are_rejected(self):
        p, ins, _, first, active = self.fixture()
        with self.assertRaisesRegex(ValueError, 'unexpected_recovery_checkpoint'):
            recovery.effective_plan(p, first[:-1], active, ins)
        for key, value, error in [('seed', -1, 'active_call_changed'),
                                  ('input_ids_sha256', 'different', 'active_input_changed')]:
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, error):
                    recovery.effective_plan(p, first, dict(active, **{key: value}), ins)

    def test_duplicate_retried_or_reordered_calls_cannot_enter_continuation(self):
        p, ins, _, first, active = self.fixture()
        ep = recovery.effective_plan(p, first, active, ins)
        retry = self.make_rows(p, ins, [p['schedule'][31]], first)
        duplicate = first + [copy.deepcopy(first[-1])]
        combined = self.make_rows(ep, ins, ep['schedule'][31:33], first)
        reordered = combined[:31] + combined[32:33] + combined[31:32]
        for invalid in [retry, duplicate, reordered]:
            with self.assertRaisesRegex(ValueError, 'call_order_changed'):
                verify_rows(ep, ins, invalid)

    def test_reserved_unknown_tokens_are_not_available_to_recorded_rows(self):
        p, ins, _, first, active = self.fixture()
        ep = recovery.effective_plan(p, first, active, ins)
        combined = self.make_rows(ep, ins, ep['schedule'][31:], first)
        # Preserve every per-call/input constraint while charging all calls at cap.
        maximal = []
        for call in ep['schedule']:
            row = self.make_rows(ep, ins, [call], maximal)[-1]
            row['output_ids'] = [4] * call['max_new_tokens']
            row['output_tokens'] = call['max_new_tokens']
            maximal.append(row)
        verify_rows(ep, ins, maximal)
        self.assertEqual(sum(r['output_tokens'] for r in maximal) + 1024, 323584)
        with self.assertRaisesRegex(ValueError, 'global_token_budget'):
            verify_rows(dict(ep, max_new_output_tokens=ep['max_new_output_tokens'] - 1),
                        ins, maximal)
        self.assertLess(sum(r['output_tokens'] for r in combined) + 1024, 323584)

    def test_overlay_cannot_delete_another_call_or_reset_deadline(self):
        p, ins, cached, first, active = self.fixture()
        ep = recovery.effective_plan(p, first, active, ins)
        start = datetime(2026, 10, 15, 13, 8, 32, tzinfo=timezone.utc)
        review = {'automatic_retries': 0, 'skipped_schedule_indexes': [31],
                  'bindings': {}, 'absolute_deadline_utc': (start + timedelta(hours=8)).isoformat(),
                  'lost_output_token_bounds': [0, 1024], 'lost_input_tokens': 3610}
        files = {recovery.REC/'recovery-review.json': review,
                 recovery.REC/'effective-plan.json': ep,
                 recovery.OUT/'plan.json': p,
                 recovery.OUT/'active-call.json': active,
                 recovery.OUT/'session-active.json': {'started_utc': start.isoformat()},
                 recovery.OUT/'cached-generations.json': cached,
                 recovery.PARENT/'inputs.json': list(ins.values())}
        with patch.object(recovery, 'read', side_effect=lambda path: files[Path(path)]), \
             patch.object(recovery, 'rows', return_value=first), \
             patch.object(recovery, 'check_bindings'):
            self.assertEqual(recovery.verify_recovery()[0], ep)
            files[recovery.REC/'effective-plan.json'] = dict(ep, schedule=ep['schedule'][:-1])
            with self.assertRaisesRegex(ValueError, 'overlay_changed'):
                recovery.verify_recovery()
            files[recovery.REC/'effective-plan.json'] = ep
            review['absolute_deadline_utc'] = (start + timedelta(hours=9)).isoformat()
            with self.assertRaisesRegex(ValueError, 'budget_reset'):
                recovery.verify_recovery()


if __name__ == '__main__':
    unittest.main()
