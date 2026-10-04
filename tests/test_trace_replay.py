import unittest
from verifier_study.trace_replay import source_trace, intervention, validate_rows, input_digest


class TraceReplayTest(unittest.TestCase):
    def test_source_excludes_final_answer(self):
        self.assertEqual(source_trace('reason\n</think>SECRET ANSWER</think>', True), 'reason\n')
        self.assertEqual(source_trace('unfinished', False), 'unfinished')
        self.assertEqual(source_trace('<think>\nreason</think>ANSWER', True), 'reason')
        with self.assertRaises(AssertionError): source_trace('missing closure', True)

    def test_token_interventions_preserve_exact_length(self):
        ids = [1, 2, 3, 4, 5]
        self.assertEqual(intervention(ids, 'half_trace', 9), [1, 2])
        self.assertEqual(intervention(ids, 'filler_trace', 9), [9]*5)
        self.assertEqual(intervention(ids, 'no_trace', 9), [])
        self.assertEqual(intervention(ids, 'observed_trace', 9), ids)

    def test_resume_rejects_duplicate_wrong_seed_and_budget(self):
        p = dict(task_id='dev', sample_index=10, seed=42, arm='observed_trace', input_ids=[1,2])
        r = {**p, 'input_ids_sha256':input_digest([1,2]), 'input_tokens':2, 'output_ids':[3], 'output_tokens':1}
        validate_rows([r], [p], 512)
        for bad in [[r,r], [{**r, 'seed':43}], [{**r, 'output_tokens':513}]]:
            with self.assertRaises(AssertionError): validate_rows(bad, [p], 512)
