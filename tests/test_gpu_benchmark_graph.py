"""CUDA-graph benchmark contracts with a fake runner: no model, no GPU, no subprocess."""
import contextlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import gpu_benchmark_graph as gbench

ROOT = Path(__file__).resolve().parents[1]
LIMITS = json.loads((ROOT / gbench.CONFIG).read_text())['limits']


class FakeRunner:
    """Static decodes at 12 tok/s, graph decodes at 30; `drift` makes the graph path diverge at that token."""

    def __init__(self, cfg=None, drift=None, fail_graph=False):
        self.drift, self.fail_graph, self.graph, self.calls = drift, fail_graph, False, []

    def environment(self):
        return {'gpu': 'fake'}

    @contextlib.contextmanager
    def graph_path(self):
        self.graph = True
        try:
            yield
        finally:
            self.graph = False

    def generate(self, kind='nonthinking', tokens=1024, sample=True, static=False, wall=900, floor=None):
        self.calls.append(dict(kind=kind, tokens=tokens, sample=sample, static=static, graph=self.graph))
        if self.graph and self.fail_graph:
            raise RuntimeError('operation not permitted when stream is capturing')
        rate = 30.0 if self.graph else 12.0
        row = list(range(tokens))
        if self.graph and self.drift is not None:
            row[self.drift:] = [-1] * (tokens - self.drift)
        marks = [{'tokens': t, 'seconds': t / rate, 'reserved_bytes': 0} for t in range(512, tokens + 1, 512)]
        return {'rows': [row], 'seconds': tokens / rate, 'segments': marks, 'stopped': None,
                'peak_bytes': 9 * 2 ** 30, 'peak_reserved_bytes': 10 * 2 ** 30, 'process_gpu_memory': None,
                'gpu': None}


class GraphBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.state = patch.object(gbench, 'nvidia_state', lambda: None)
        self.state.start()

    def tearDown(self):
        self.state.stop()

    def test_pairs_run_static_then_graph_and_report_identity_and_speed(self):
        runner = FakeRunner()
        report = gbench.benchmark(runner, LIMITS, log=lambda *a: None)
        self.assertEqual(list(report['tests']), ['greedy_static', 'greedy_graph', 'static_1024', 'graph_1024',
                                                 'static_8192', 'graph_8192'])
        self.assertEqual([c['graph'] for c in runner.calls], [False, True] * 3)
        self.assertTrue(all(c['static'] for c in runner.calls))
        self.assertEqual([c['sample'] for c in runner.calls], [False, False] + [True] * 4)
        self.assertEqual(runner.calls[-1]['kind'], 'long')
        self.assertEqual(report['identity']['depth'],
                         {'identical': True, 'first_divergence': 8192, 'compared_tokens': 8192})
        self.assertAlmostEqual(report['tests']['graph_8192']['speedup_vs_static'], 2.5)
        self.assertTrue(report['tests']['graph_8192']['meets_probe_rule'])
        self.assertEqual(report['tests']['static_8192']['settings']['wall'], LIMITS['soft_call_seconds'])

    def test_divergence_and_capture_failure_are_data(self):
        report = gbench.benchmark(FakeRunner(drift=147), LIMITS, log=lambda *a: None)
        self.assertEqual(report['identity']['greedy'],
                         {'identical': False, 'first_divergence': 147, 'compared_tokens': 256})
        report = gbench.benchmark(FakeRunner(fail_graph=True), LIMITS, log=lambda *a: None)
        self.assertIn('stream is capturing', report['tests']['graph_8192']['error'])
        self.assertIn('tokens_per_second', report['tests']['static_8192'])
        self.assertEqual(report['identity'], {})


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'configs').mkdir()
        shutil.copy(ROOT / gbench.CONFIG, self.root / gbench.CONFIG)
        (self.root / 'runs').mkdir()
        self.state = patch.object(gbench, 'nvidia_state', lambda: None)
        self.state.start()

    def tearDown(self):
        self.state.stop()
        self.tmp.cleanup()

    def run_once(self, free=12000):
        return gbench.run(self.root, runner_factory=FakeRunner, free_mib=lambda: free, log=lambda *a: None)

    def test_writes_one_report_and_refuses_a_second(self):
        path = self.run_once()
        report = json.loads(path.read_text())
        self.assertEqual(path, self.root / gbench.OUT / 'benchmark.json')
        self.assertFalse(report['outputs_kept'])
        self.assertNotIn('rows', json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'benchmark_already_recorded'):
            self.run_once()

    def test_refuses_below_the_card_floor_or_beside_a_campaign(self):
        floor = LIMITS['gpu_minimum_free_mib']
        with self.assertRaisesRegex(ValueError, 'insufficient_free_vram: %d MiB free, guard %d MiB' % (
                floor - 1, floor)):
            self.run_once(free=floor - 1)
        lock = self.root / 'runs' / 'x-campaign' / 'campaign.lock'
        lock.parent.mkdir()
        lock.write_text('1')
        with self.assertRaisesRegex(ValueError, 'campaign_running'):
            self.run_once()
        self.assertFalse((self.root / gbench.OUT).exists())


if __name__ == '__main__':
    unittest.main()
