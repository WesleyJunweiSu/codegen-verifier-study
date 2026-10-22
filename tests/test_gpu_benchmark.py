"""GPU benchmark contracts with a fake runner: no model, no GPU, no subprocess."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import gpu_benchmark as bench

ROOT = Path(__file__).resolve().parents[1]
LIMITS = dict(json.loads((ROOT / bench.CONFIG).read_text())['limits'], guard_peak_vram_bytes=11 * 2 ** 30)


class FakeRunner:
    """Deterministic stand-in: 20 tok/s at batch 1, a cliff past 3,300 tokens unless the cache is static."""

    def __init__(self, cfg=None, fail=(), per_sequence_bytes=2 ** 30):
        self.fail, self.per_sequence_bytes, self.calls = set(fail), per_sequence_bytes, []

    def environment(self):
        return {'gpu': 'fake', 'kv_bytes_per_token': 147456, 'prompt_tokens': {'nonthinking': 60, 'long': 1400}}

    def forward_step_seconds(self):
        return 0.03

    def generate(self, kind='nonthinking', batch=1, tokens=bench.TOKENS, sample=True, kernel=None, static=False,
                 wall=bench.TEST_WALL_SECONDS, floor=None):
        self.calls.append(dict(kind=kind, batch=batch, tokens=tokens, sample=sample, kernel=kernel, static=static,
                               wall=wall, floor=floor))
        if (kernel or ('static' if static else None)) in self.fail:
            raise RuntimeError('No available kernel')
        segments, seconds, stopped, made = [], 0.0, None, 0
        for made in range(bench.SEGMENT, tokens + 1, bench.SEGMENT):
            rate = 20.0 if static or made <= 3328 else 5.0
            seconds += bench.SEGMENT * (1 + 0.5 * (batch - 1)) / rate  # a batch step costs more
            segments.append({'tokens': made, 'seconds': seconds, 'reserved_bytes': 9 * 2 ** 30})
            if floor and rate < floor:
                stopped = 'floor'
                break
        made = made if stopped else tokens
        row = list(range(made)) if not sample else [7] * made
        if kernel == 'MATH' and not sample:
            row = row[:100] + [-1] * (made - 100)
        return {'rows': [row] * batch, 'seconds': seconds, 'segments': segments, 'stopped': stopped,
                'peak_bytes': 8 * 2 ** 30 + batch * self.per_sequence_bytes, 'peak_reserved_bytes': 10 * 2 ** 30,
                'process_gpu_memory': None, 'gpu': None}


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.state = patch.object(bench, 'nvidia_state', lambda: None)
        self.state.start()

    def tearDown(self):
        self.state.stop()

    def run_benchmark(self, runner):
        return bench.benchmark(runner, LIMITS, log=lambda *a: None)

    def test_every_test_runs_once_in_order_and_reports_rates(self):
        runner = FakeRunner(per_sequence_bytes=2 ** 28)
        report = self.run_benchmark(runner)
        names = list(report['tests'])
        self.assertEqual(names, ['baseline', 'kernel_flash_attention', 'kernel_efficient_attention', 'kernel_math',
                                 'static_cache', 'batch_2', 'batch_4', 'batch_8', 'baseline_8192',
                                 'static_cache_8192'])
        self.assertAlmostEqual(report['tests']['baseline']['tokens_per_second'], 20.0)
        self.assertAlmostEqual(report['tests']['batch_4']['speedup_vs_baseline'], 4 / 2.5)
        self.assertEqual(report['forward_step_seconds'], 0.03)
        depth = report['tests']['baseline_8192']
        self.assertEqual((depth['stopped'], depth['output_tokens']), ('floor', 3584))  # first slow segment
        self.assertEqual(depth['segment_tokens_per_second'], [20.0] * 6 + [5.0])
        self.assertEqual(depth['settings']['wall'], 1500)
        self.assertAlmostEqual(depth['last_to_first_segment'], 0.25)
        self.assertAlmostEqual(report['tests']['static_cache_8192']['last_to_first_segment'], 1.0)
        self.assertFalse(depth['meets_probe_rule'])
        self.assertTrue(report['tests']['static_cache_8192']['meets_probe_rule'])
        static = report['tests']['static_cache_8192']
        self.assertEqual((static['stopped'], static['output_tokens']), (None, bench.DEPTH))
        projected = report['tests']['batch_4']['projected_peak_bytes_pool_shape']
        self.assertEqual(projected, 8 * 2 ** 30 + 4 * 2 ** 28 + 4 * 147456 * (1369 + 4096 - 60 - 1024))
        self.assertEqual(report['greedy']['kernel_math']['first_divergence'], 100)
        self.assertEqual(report['greedy']['static_cache']['first_divergence'], bench.GREEDY)
        sampled = [c for c in runner.calls if c['sample']]
        self.assertEqual(len(sampled), 10)
        self.assertTrue(all(c['kind'] == 'long' for c in sampled if c['tokens'] == bench.DEPTH))

    def test_a_failing_variant_is_data_and_the_rest_still_run(self):
        report = self.run_benchmark(FakeRunner(fail={'FLASH_ATTENTION', 'static'}, per_sequence_bytes=2 ** 28))
        self.assertIn('No available kernel', report['tests']['kernel_flash_attention']['error'])
        self.assertIn('error', report['tests']['static_cache'])
        self.assertNotIn('static_cache_8192', report['tests'])
        self.assertIn('tokens_per_second', report['tests']['kernel_math'])
        self.assertIn('baseline_8192', report['tests'])
        self.assertEqual(report['greedy']['kernel_flash_attention'], {'error': 'RuntimeError'})

    def test_batches_stop_growing_once_a_peak_passes_the_guard(self):
        report = self.run_benchmark(FakeRunner(per_sequence_bytes=2 ** 30))  # 8 GiB + 4 GiB at n = 4
        self.assertTrue(report['tests']['batch_4']['over_guard'])
        self.assertNotIn('batch_8', report['tests'])
        self.assertFalse(report['tests']['batch_2']['over_guard'])

    def test_segment_rates_and_divergence(self):
        marks = [{'tokens': 256, 'seconds': 12.8}, {'tokens': 512, 'seconds': 25.6}, {'tokens': 768, 'seconds': 76.8}]
        self.assertEqual(bench.segment_rates(marks), [20.0, 20.0, 5.0])
        self.assertEqual(bench.first_divergence([1, 2, 3], [1, 2, 4]), 2)
        self.assertEqual(bench.first_divergence([1, 2], [1, 2, 3]), 2)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'configs').mkdir()
        shutil.copy(ROOT / bench.CONFIG, self.root / bench.CONFIG)
        (self.root / 'runs').mkdir()
        self.state = patch.object(bench, 'nvidia_state', lambda: None)
        self.state.start()

    def tearDown(self):
        self.state.stop()
        self.tmp.cleanup()

    def run_once(self, free=12000):
        return bench.run(self.root, runner_factory=lambda cfg: FakeRunner(cfg, per_sequence_bytes=2 ** 28),
                         free_mib=lambda: free, log=lambda *a: None)

    def test_writes_one_report_and_refuses_a_second(self):
        path = self.run_once()
        report = json.loads(path.read_text())
        self.assertEqual(path, self.root / bench.OUT / 'benchmark.json')
        self.assertFalse(report['outputs_kept'])
        self.assertEqual(report['free_mib_before'], 12000)
        self.assertNotIn('rows', json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'benchmark_already_recorded'):
            self.run_once()

    def test_refuses_below_the_free_memory_guard_or_beside_a_campaign(self):
        with self.assertRaisesRegex(ValueError, r'insufficient_free_vram: 9000 MiB free, guard \d+ MiB'):
            self.run_once(free=9000)
        lock = self.root / 'runs' / 'x-campaign' / 'campaign.lock'
        lock.parent.mkdir()
        lock.write_text('1')
        with self.assertRaisesRegex(ValueError, 'campaign_running'):
            self.run_once()
        self.assertFalse((self.root / bench.OUT).exists())


if __name__ == '__main__':
    unittest.main()
