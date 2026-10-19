import json
from pathlib import Path
import unittest

from verifier_study.missingness_sensitivity import (arm_bounds, breakdown_lambda, contrast_bounds,
                                                     sensitivity_curve)

ROOT = Path(__file__).resolve().parents[1]


def cell(outcome, reason=None):
    return {'outcome': outcome, 'reason': reason or ('candidate_fail' if outcome == 'failure' else outcome)}


def matrix(pairs):
    return [{'task_id': 't%d' % i, 'arms': {'a': a, 'b': b}} for i, (a, b) in enumerate(pairs)]


def worst_case(m, left, right):
    lo = hi = 0.0
    span = {'success': (1, 1), 'failure': (0, 0), 'unknown': (0, 1)}
    for row in m:
        a, b = span[row['arms'][left]['outcome']], span[row['arms'][right]['outcome']]
        lo += a[0] - b[1]
        hi += a[1] - b[0]
    return lo / len(m), hi / len(m)


class SensitivityTests(unittest.TestCase):
    def setUp(self):
        s, f, u = cell('success'), cell('failure'), cell('unknown', 'incomplete_generation')
        self.m = matrix([(s, f), (s, s), (f, f), (u, s), (u, f), (s, u), (f, cell('unknown', 'invalid_reference')), (u, u)])

    def test_lambda_one_is_worst_case_and_zero_is_point(self):
        b1 = contrast_bounds(self.m, 'a', 'b', 1.0)
        self.assertAlmostEqual(b1['lower'], worst_case(self.m, 'a', 'b')[0])
        self.assertAlmostEqual(b1['upper'], worst_case(self.m, 'a', 'b')[1])
        b0 = contrast_bounds(self.m, 'a', 'b', 0.0)
        self.assertAlmostEqual(b0['lower'], b0['upper'])

    def test_intervals_are_nested_in_lambda(self):
        curve = sensitivity_curve(self.m, 'a', 'b', [0, .1, .25, .5, .75, 1])
        for small, big in zip(curve, curve[1:]):
            self.assertLessEqual(big['lower'], small['lower'] + 1e-12)
            self.assertGreaterEqual(big['upper'], small['upper'] - 1e-12)

    def test_mar_uses_other_arm_stratum(self):
        s, f, u = cell('success'), cell('failure'), cell('unknown')
        # Arm a succeeds whenever b succeeds and fails whenever b fails.
        m = matrix([(s, s), (s, s), (f, f), (f, f), (u, s), (u, f)])
        b0 = contrast_bounds(m, 'a', 'b', 0.0)
        self.assertAlmostEqual(b0['lower'], 0.0)

    def test_ineligible_reasons_stay_mar(self):
        restricted = contrast_bounds(self.m, 'a', 'b', 1.0, {'incomplete_generation'})
        full = contrast_bounds(self.m, 'a', 'b', 1.0)
        self.assertLess(restricted['upper'] - restricted['lower'], full['upper'] - full['lower'])
        self.assertEqual(restricted['eligible_unknown_cells'], full['eligible_unknown_cells'] - 1)

    def test_no_observed_rate_is_always_worst_case(self):
        u = cell('unknown')
        m = matrix([(u, cell('success')), (u, cell('failure'))])
        b0 = contrast_bounds(m, 'a', 'b', 0.0)
        self.assertEqual((b0['lower'], b0['upper']), worst_case(m, 'a', 'b'))

    def test_breakdown_and_arm_bounds(self):
        s, f = cell('success'), cell('failure')
        m = matrix([(s, f)] * 4 + [(cell('unknown'), s)] * 4)
        self.assertIsNone(breakdown_lambda(matrix([(s, f)] * 3), 'a', 'b', [0, .5, 1]))
        self.assertIsNotNone(breakdown_lambda(m, 'a', 'b', [0, .5, 1]))
        ab = arm_bounds(m, 'a', 1.0)
        self.assertAlmostEqual(ab['lower'], 0.5)
        self.assertAlmostEqual(ab['upper'], 1.0)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            contrast_bounds(self.m, 'a', 'b', 1.5)
        with self.assertRaises(ValueError):
            contrast_bounds(matrix([(cell('success'), {'outcome': 'pass'})]), 'a', 'b', 0)

    def test_real_artifacts_reproduce_frozen_worst_case_bounds(self):
        for run, contrasts in (('bigcode-trace-content-20261017', (('saved_prefix', 'filler'), ('saved_prefix', 'empty'))),
                               ('bigcode-answer-budget-20261015', (('reserved', 'original'), ('reserved', 'no_trace')))):
            m = json.loads((ROOT / 'runs' / run / 'development-task-matrix.json').read_text())
            analysis = json.loads((ROOT / 'runs' / run / 'development-analysis.json').read_text())
            saved = analysis['aggregate']['contrasts'] if 'contrasts' in analysis.get('aggregate', {}) else analysis['contrasts']
            for left, right in contrasts:
                b = contrast_bounds(m, left, right, 1.0)
                frozen = saved['%s_minus_%s' % (left, right)]['paired_difference_bounds']
                self.assertAlmostEqual(b['lower'], frozen[0])
                self.assertAlmostEqual(b['upper'], frozen[1])

    def test_reason_curve_requires_reasons_on_every_unknown(self):
        from analyze_unknown_sensitivity import reasons_complete
        m = matrix([(cell('success'), {'outcome': 'unknown'}), (cell('unknown', 'incomplete_generation'), cell('failure'))])
        self.assertFalse(reasons_complete(m, 'a', 'b', True))
        self.assertTrue(reasons_complete(m[1:], 'a', 'b', True))
        self.assertFalse(reasons_complete(m[1:], 'a', 'b', False))

    def test_saved_report_matches_recomputation(self):
        from analyze_unknown_sensitivity import OUT_JSON, analyse
        saved = (ROOT / OUT_JSON).read_text(encoding='utf-8')
        self.assertEqual(saved, json.dumps(analyse(), indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    unittest.main()
