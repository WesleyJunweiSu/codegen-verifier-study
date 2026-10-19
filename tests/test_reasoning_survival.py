import json
from pathlib import Path
import random
import unittest

from verifier_study.reasoning_survival import (conformal_lower_bound, cross_fit, deduplicate, fit_predictor,
                                               kaplan_meier, label, repeat_share, trace_record)

ROOT = Path(__file__).resolve().parents[1]
OPEN, CLOSE = 151667, 151668


def rec(ids, cap=4096, seed=1, task='T/1', soft=False, eos=False, sha='x'):
    return {'task_id': task, 'seed': seed, 'input_ids_sha256': sha, 'input_tokens': 10, 'max_new_tokens': cap,
            'output_ids': ids, 'soft_time_limit_reached': soft, 'eos_seen': eos}


def synthetic(rng, n, horizon, cap=4096):
    """Looping traces think long; others close earlier. Only a 600-token prefix is stored."""
    rows = []
    for i in range(n):
        loop = rng.random() < 0.5
        if loop:
            head = [rng.randrange(1000, 90000) for _ in range(150)]
            cycle = [rng.randrange(1000, 90000) for _ in range(7)]
            ids = [OPEN] + head + cycle * 70
            time = rng.randint(3200, 6000)
        else:
            ids = [OPEN] + [rng.randrange(1000, 90000) for _ in range(600)]
            time = rng.randint(700, 3600)
        observed = time <= cap
        row = {'task_id': 'S/%d' % i, 'seed': i, 'ids': ids[:600], 'time': min(time, cap), 'observed': observed,
               'kind': 'closed' if observed else 'cap', 'cap': cap, 'loop': loop, 'true_time': time}
        row['_y'] = label(row, horizon)
        rows.append(row)
    return rows


class ReasoningSurvivalTests(unittest.TestCase):
    def test_trace_record_kinds(self):
        self.assertIsNone(trace_record(rec([5, 6]), 's', OPEN, CLOSE))
        closed = trace_record(rec([OPEN, 5, 6, CLOSE, 9]), 's', OPEN, CLOSE)
        self.assertEqual((closed['time'], closed['observed'], closed['kind']), (4, True, 'closed'))
        self.assertEqual(trace_record(rec([OPEN] + [5] * 9, cap=10), 's', OPEN, CLOSE)['kind'], 'cap')
        self.assertEqual(trace_record(rec([OPEN, 5], soft=True), 's', OPEN, CLOSE)['kind'], 'soft_wall')
        self.assertEqual(trace_record(rec([OPEN, 5], eos=True), 's', OPEN, CLOSE)['kind'], 'eos_unclosed')

    def test_deduplicate_keeps_longest_and_checks_prefix(self):
        a = trace_record(rec([OPEN, 1, 2, 3, 4]), 'long', OPEN, CLOSE)
        b = trace_record(rec([OPEN, 1, 2], cap=3), 'short', OPEN, CLOSE)
        c = trace_record(rec([OPEN, 9, 9], cap=3), 'bad', OPEN, CLOSE)
        kept, report = deduplicate([a, b])
        self.assertEqual((len(kept), kept[0]['source'], report['prefix_inconsistent']), (1, 'long', []))
        _, report = deduplicate([a, c])
        self.assertEqual(len(report['prefix_inconsistent']), 1)

    def test_repeat_share(self):
        rng = random.Random(0)
        self.assertEqual(repeat_share([rng.randrange(10 ** 9) for _ in range(400)], 400), 0.0)
        self.assertGreater(repeat_share([1, 2, 3, 4, 5] * 80, 400), 0.9)

    def test_kaplan_meier_known_values(self):
        rows = [{'time': 2, 'observed': True}, {'time': 3, 'observed': False}, {'time': 4, 'observed': True}, {'time': 5, 'observed': False}]
        curve = kaplan_meier(rows, 10)
        self.assertEqual([(p['time'], p['at_risk']) for p in curve], [(2, 4), (4, 2)])
        self.assertAlmostEqual(curve[-1]['survival'], 0.75 * 0.5)

    def test_label_identification(self):
        self.assertEqual(label({'observed': True, 'time': 100}, 50), 50)
        self.assertEqual(label({'observed': False, 'time': 60}, 50), 50)
        self.assertIsNone(label({'observed': False, 'time': 40}, 50))

    def test_conformal_coverage_on_synthetic_traces(self):
        rng = random.Random(20261019)
        horizon, alpha, t = 3072, 0.1, 512
        covered = total = 0
        for _ in range(20):
            train, cal, test = (synthetic(rng, 80, horizon) for _ in range(3))
            train = [r for r in train if r['time'] > t]
            cal = [r for r in cal if r['time'] > t]
            predict = fit_predictor(train, t)
            for row in (r for r in test if r['time'] > t):
                bound = conformal_lower_bound(predict, cal, row['ids'], t, alpha)
                covered += min(row['true_time'], horizon) >= bound
                total += 1
        self.assertGreaterEqual(covered / total, 1 - alpha - 0.03)

    def test_cross_fit_switches_looping_traces_rarely_prematurely(self):
        rows = synthetic(random.Random(7), 240, 3072)
        result = cross_fit(rows, 512, 3072, 3072, 0.1)
        loops = {r['task_id'] for r in rows if r['loop']}
        switched = [d for d in result['decisions'] if d['switch']]
        self.assertGreater(len(switched), 0.5 * len(loops))
        self.assertLessEqual(result['premature_switches'], 0.1 * result['usable'] + 3)
        for d in result['decisions']:
            self.assertLess(d['calibration_size'], result['usable'])

    def test_saved_phase1_report_matches_recomputation(self):
        from reasoning_survival import OUT_JSON, analyse
        result = analyse()
        self.assertEqual((ROOT / OUT_JSON).read_text(encoding='utf-8'), json.dumps(result, indent=1, sort_keys=True) + '\n')
        self.assertEqual(result['deduplication']['prefix_inconsistent'], [])
        self.assertEqual(result['tasks'], 48)


if __name__ == '__main__':
    unittest.main()
