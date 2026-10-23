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
ORDER = ['greedy_static', 'greedy_graph', 'static_1024_a', 'graph_1024_a', 'graph_1024_b', 'static_1024_b',
         'static_8192_a', 'graph_8192_a', 'graph_8192_b', 'static_8192_b']


class FakeRunner:
    """Static decodes at 12 tok/s, graph decodes at 30 after a slow first segment (prefill and capture).

    `drift` makes graph rows diverge at that token, `fail_graph` makes capture fail, `cut` stops the second
    graph depth run on the floor, `unrouted` makes graph_path a no-op, `unstable` makes the last static
    run of each group differ from the first."""

    def __init__(self, cfg=None, drift=None, fail_graph=False, cut=False, unrouted=False, unstable=False):
        self.drift, self.fail_graph, self.cut, self.unrouted = drift, fail_graph, cut, unrouted
        self.unstable = unstable
        self.graph, self.calls, self.graph_calls = False, [], []

    def environment(self):
        return {'gpu': 'fake'}

    @contextlib.contextmanager
    def graph_path(self):
        self.graph, self.graph_calls = not self.unrouted, []
        try:
            yield
        finally:
            self.graph = False

    def generate(self, kind='nonthinking', tokens=1024, sample=True, static=False, wall=900, floor=None):
        self.calls.append(dict(kind=kind, tokens=tokens, sample=sample, static=static, graph=self.graph))
        if self.graph:
            self.graph_calls.append('cuda')
            if self.fail_graph:
                raise RuntimeError('operation not permitted when stream is capturing')
        made = tokens // 2 if self.graph and self.cut and tokens == 8192 and len(self.calls) == 9 else tokens
        row = list(range(made))
        if self.graph and self.drift is not None:
            row[self.drift:] = [-1] * (made - self.drift)
        if self.unstable and not self.graph and len(self.calls) in (6, 10):
            row[50:] = [-2] * (made - 50)
        rate, marks, seconds = (30.0 if self.graph else 12.0), [], 0.0
        for t in range(512, made + 1, 512):
            seconds += 512 / (rate / 2 if t == 512 else rate)
            marks.append({'tokens': t, 'seconds': seconds, 'reserved_bytes': 0})
        return {'rows': [row], 'seconds': seconds, 'segments': marks, 'stopped': 'floor' if made < tokens else None,
                'peak_bytes': 9 * 2 ** 30, 'peak_reserved_bytes': 10 * 2 ** 30, 'process_gpu_memory': None,
                'gpu': None}


def bench(runner):
    return gbench.benchmark(runner, LIMITS, log=lambda *a: None)


class GraphBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.state = patch.object(gbench, 'nvidia_state', lambda: None)
        self.state.start()

    def tearDown(self):
        self.state.stop()

    def test_groups_run_in_abba_order_and_report_identity_and_steady_speedup(self):
        runner = FakeRunner()
        report = bench(runner)
        self.assertEqual(list(report['tests']), ORDER)
        self.assertEqual([c['graph'] for c in runner.calls], [False, True] + [False, True, True, False] * 2)
        self.assertTrue(all(c['static'] for c in runner.calls))
        self.assertEqual(runner.calls[-1]['kind'], 'long')
        self.assertEqual({g: v['verdict'] for g, v in report['identity'].items()},
                         {'greedy': 'identical', 'short': 'identical', 'depth': 'identical'})
        self.assertAlmostEqual(report['speedup']['depth'], 2.5)  # steady rates: the first segment is left out
        self.assertAlmostEqual(report['speedup']['short'], 2.5)
        self.assertNotIn('greedy', report['speedup'])
        graph = report['tests']['graph_8192_a']
        self.assertEqual((graph['steady_tokens_per_second'], graph['graph_calls_on_cuda']), (30.0, 1))
        self.assertLess(graph['tokens_per_second'], 30.0)
        self.assertTrue(graph['meets_probe_rule'])
        self.assertEqual(report['tests']['static_8192_b']['settings']['wall'], LIMITS['soft_call_seconds'])

    def test_a_divergence_is_a_numerics_change(self):
        report = bench(FakeRunner(drift=147))
        self.assertEqual(report['identity']['greedy']['verdict'], 'diverged')
        self.assertEqual(report['identity']['greedy']['runs']['greedy_graph']['first_divergence'], 147)
        self.assertEqual(report['identity']['depth']['runs']['static_8192_b']['verdict'], 'identical')

    def test_a_cut_or_unrouted_run_leaves_the_group_undecided(self):
        report = bench(FakeRunner(cut=True))
        self.assertEqual(report['identity']['depth']['runs']['graph_8192_b']['verdict'], 'undecided')
        self.assertEqual(report['identity']['depth']['verdict'], 'undecided')
        self.assertFalse(report['tests']['graph_8192_b']['meets_probe_rule'])
        self.assertEqual(report['identity']['short']['verdict'], 'identical')
        report = bench(FakeRunner(unrouted=True))
        self.assertEqual({v['verdict'] for v in report['identity'].values()}, {'undecided'})
        self.assertEqual(report['tests']['graph_1024_a']['graph_calls_on_cuda'], 0)

    def test_a_static_reference_that_does_not_reproduce_leaves_the_group_undecided(self):
        report = bench(FakeRunner(unstable=True))
        depth = report['identity']['depth']
        self.assertEqual(depth['runs']['static_8192_b']['verdict'], 'reference_not_reproducible')
        self.assertEqual(depth['runs']['graph_8192_a']['verdict'], 'identical')
        self.assertEqual(depth['verdict'], 'undecided')
        report = bench(FakeRunner(unstable=True, drift=147))  # a divergence cannot be pinned on the graph path
        self.assertEqual(report['identity']['depth']['runs']['graph_8192_a']['verdict'], 'diverged')
        self.assertEqual(report['identity']['depth']['verdict'], 'undecided')

    def test_a_capture_failure_is_data_and_leaves_no_speedup(self):
        report = bench(FakeRunner(fail_graph=True))
        self.assertIn('stream is capturing', report['tests']['graph_8192_a']['error'])
        self.assertIn('tokens_per_second', report['tests']['static_8192_b'])
        self.assertEqual(report['identity']['depth']['verdict'], 'undecided')
        self.assertEqual(report['speedup'], {})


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
