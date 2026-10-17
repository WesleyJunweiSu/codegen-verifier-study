"""Literal contracts for exact-ID bodies, missing anchors and bounded records."""
import copy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import trace_content as runner
from verifier_study.answer_budget import answer_seed
from verifier_study.bigcode_budget import digest, extract_and_gate
from verifier_study.trace_content import ARMS, split_prefix, control_ids, schedule, validate_rows, decisions


class TraceContentTests(unittest.TestCase):
    def parts(self, prefix):
        return split_prefix([20, 21], prefix, [1, 2], 9, [9, 10], [10], [99])

    def test_natural_closure_preserves_generated_opening_and_closing(self):
        parts = self.parts([1, 2, 3, 4, 9])
        self.assertEqual(parts['body_ids'], [3, 4])
        self.assertEqual(parts['anchor_input_ids'], [20, 21, 1, 2, 3, 4, 9, 10])
        self.assertEqual(control_ids(parts, 'filler', 13), [20, 21, 1, 2, 13, 13, 9, 10])
        self.assertEqual(control_ids(parts, 'empty', 13), [20, 21, 1, 2, 9, 10])
        self.assertEqual(parts['closure'], 'natural')

    def test_forced_closure_eos_removal_and_no_retokenization(self):
        parts = self.parts([1, 2, 7, 7, 7, 99])
        self.assertEqual(parts['removed_terminal_eos_ids'], [99])
        self.assertEqual(parts['closure'], 'forced')
        self.assertEqual(control_ids(parts, 'filler', 13)[4:-2], [13, 13, 13])
        self.assertEqual(len(control_ids(parts, 'empty', 13)), len(parts['anchor_input_ids']) - 3)
        for prefix, message in [([7, 1, 2], 'not_at_start'), ([1, 2, 1], 'ambiguous'), ([1, 2, 9, 7], 'not_terminal')]:
            with self.assertRaisesRegex(ValueError, message): self.parts(prefix)

    def test_schedule_all48_both_controls_same_answer_seed(self):
        ids = ['BigCodeBench/509', 'BigCodeBench/657', 'BigCodeBench/1039'] + ['literal/' + str(i) for i in range(45)]
        calls = schedule(ids)
        self.assertEqual(len(calls), 96)
        self.assertEqual(sum(c['max_new_tokens'] for c in calls), 98304)
        for tid in ids:
            selected = [c for c in calls if c['task_id'] == tid]
            self.assertEqual({c['arm'] for c in selected}, {'filler', 'empty'})
            self.assertEqual({c['seed'] for c in selected}, {answer_seed(tid)})

    def fixture(self):
        tid = 'literal/0'; calls = schedule([tid])
        plan = {'task_ids': [tid], 'schedule': calls, 'max_new_output_tokens': 98304,
                'model': 'literal-model', 'sampling': {'eos_token_id': [99]}}
        inputs = {(tid, arm): {'input_ids': [1, 2, 9], 'input_ids_sha256': digest([1, 2, 9]),
                  'selection_prefix': '<think>\n</think>\n\n', 'prelude': '', 'entry_point': 'solve'} for arm in ('filler', 'empty')}
        return tid, plan, inputs

    def test_cost_order_selection_and_missing_outcomes(self):
        tid, plan, inputs = self.fixture(); call = plan['schedule'][0]; inp = inputs[tid, call['arm']]
        raw = 'def solve():\n    return 1\n'
        row = dict(call, model='literal-model', input_ids_sha256=inp['input_ids_sha256'], input_tokens=3,
                   output_ids=[5, 99], output_tokens=2, raw_output=raw, wall_seconds=1.5,
                   cap_hit=False, eos_seen=True, soft_time_limit_reached=False,
                   selection=extract_and_gate(inp['selection_prefix'] + raw, 'reasoning', '', 'solve'))
        validate_rows(plan, inputs, [row])
        anchor = {'task_id': tid, 'decision': {'task_id': tid, 'arm': 'saved_prefix', 'code': None,
                  'generation_complete': False, 'selection': None, 'source': 'parent_missing'}}
        chosen = decisions(plan, inputs, [anchor], [row])
        self.assertEqual([d['arm'] for d in chosen], list(ARMS))
        self.assertFalse(chosen[0]['generation_complete'])
        self.assertEqual(sum(d['generation_complete'] for d in chosen), 1)
        for key, value, message in [('input_tokens', 4, 'input_changed'), ('output_tokens', 3, 'token_charge'),
                                    ('seed', 0, 'order_or_seed'), ('wall_seconds', float('nan'), 'metadata')]:
            bad = dict(row, **{key: value})
            with self.assertRaisesRegex(ValueError, message): validate_rows(plan, inputs, [bad])
        with self.assertRaisesRegex(ValueError, 'order_or_seed'): validate_rows(plan, inputs, [row, row])

    def test_reconstructs47_anchors_and509_without_selection_filter(self):
        ids = ['BigCodeBench/509', 'BigCodeBench/657', 'BigCodeBench/1039'] + ['literal/' + str(i) for i in range(45)]
        plan = {'task_ids': ids, 'close_id': 9, 'forced_suffix': [9, 10], 'newlines': [10], 'sampling': {'eos_token_id': [99]}}
        parent_inputs = {(tid, 'reasoning'): {'input_ids': [20, 21], 'prelude': '', 'entry_point': 'solve'} for tid in ids}
        expected_ids = [20, 21, 1, 2, 3, 4, 9, 10]
        generation, selected, existing = [], [], {}
        for tid in ids:
            generation.append({'task_id': tid, 'stage': 'reserved_reason', 'output_ids': [1, 2, 3, 4], 'output_tokens': 4})
            present = tid != 'BigCodeBench/509'
            selected.append({'task_id': tid, 'arm': 'reserved', 'code': None, 'generation_complete': present, 'selection': None, 'source': 'new' if present else 'missing'})
            if present:
                generation.append({'task_id': tid, 'stage': 'reserved_answer', 'input_ids_sha256': digest(expected_ids),
                    'input_tokens': 8, 'seed': answer_seed(tid), 'max_new_tokens': 1024, 'model': runner.base.CFG['model'],
                    'input_adaptation': {'injected_ids': [9, 10], 'removed_terminal_eos_ids': []}, 'soft_time_limit_reached': True})
            for arm in ('filler', 'empty'): existing[tid, arm] = {'selection_prefix': '<think>\n</think>\n\n'}
        lost = {'task_id': ids[0], 'input_ids_sha256': digest(expected_ids), 'input_tokens': 8}
        with patch.object(runner, 'read', return_value=lost):
            inputs, anchors, audit = runner.build_records(plan, parent_inputs, generation, selected,
                {'opening_ids': [1, 2], 'filler_id': 13}, existing=existing)
            self.assertEqual((len(inputs), len(anchors), len(audit)), (96, 48, 48))
            self.assertFalse(anchors[0]['decision']['generation_complete'])
            self.assertTrue(all(a['parent_answer_soft_stop'] for a in anchors[1:]))
            broken = copy.deepcopy(generation)
            next(r for r in broken if r['stage'] == 'reserved_answer')['input_ids_sha256'] = 'changed'
            with self.assertRaisesRegex(ValueError, 'saved_answer_input'):
                runner.build_records(plan, parent_inputs, broken, selected, {'opening_ids': [1, 2], 'filler_id': 13}, existing=existing)

    def test_interrupted_journal_refuses_silent_retry_before_gpu_access(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(runner, 'OUT', Path(directory)), patch.object(runner, 'verified', return_value=({}, {}, [])), patch.object(runner.subprocess, 'check_output', side_effect=AssertionError('must_not_query_gpu')):
            active = Path(directory) / 'active-call.json'
            active.write_text('{"literal_interrupted_cost": "unknown0..1024"}', encoding='utf-8')
            before = active.read_bytes()
            with self.assertRaisesRegex(ValueError, 'no_automatic_restart:active-call'):
                runner.generate()
            self.assertEqual(active.read_bytes(), before)

    def test_seal_gate_refuses_before_any_parent_or_scoring_read(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(runner, 'OUT', Path(directory)), patch.object(runner, 'verified', side_effect=AssertionError('must_not_read')):
            with self.assertRaisesRegex(ValueError, 'generation_not_sealed'): runner.audit_seal()


if __name__ == '__main__': unittest.main()
