"""Literal and fake-backend contracts for the budget-matched iid pool; no model, no execution."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import iid_pool as script
from verifier_study import iid_pool as pool
from verifier_study.bigcode_budget import seed_for

CFG = {'seed_namespace': 'literal', 'limits': {'output_per_task': 10, 'calls_per_task': 4,
                                                'max_new_calls': 100, 'max_new_output_tokens': 1000}}
IDS = ['t/0', 't/1']


def sample(tid, index, tokens, code=None, eligible=True, max_new=None):
    return {'task_id': tid, 'arm': 'iid', 'call_index': index, 'seed': seed_for(CFG, tid, 'iid', index),
            'max_new_tokens': max_new, 'output_ids': [1] * tokens, 'output_tokens': tokens, 'wall_seconds': 1.0,
            'selection': {'eligible': eligible, 'code': code or ('def f():\n    return %d\n' % index)}}


def run_schedule(cached, lengths):
    """Drive next_call with a fixed output length per call; return the new rows."""
    new = []
    while True:
        call = pool.next_call(CFG, IDS, cached, new)
        if call is None:
            return new
        tokens = min(lengths(call), call['max_new_tokens'])
        new.append(sample(call['task_id'], call['call_index'], tokens, max_new=call['max_new_tokens']))


class ScheduleTests(unittest.TestCase):
    def test_round_major_order_cache_reuse_and_budget_stop(self):
        cached = [sample('t/0', 0, 3, max_new=10)]
        new = run_schedule(cached, lambda call: 4)
        order = [(r['task_id'], r['call_index']) for r in new]
        self.assertEqual(order[:3], [('t/1', 0), ('t/0', 1), ('t/1', 1)])
        for tid in IDS:
            spent = sum(r['output_tokens'] for r in cached + new if r['task_id'] == tid)
            self.assertEqual(spent, 10)  # every token of the per-task budget, never more
        self.assertEqual(new[-1]['max_new_tokens'], new[-1]['output_tokens'])
        pool.validate_rows(CFG, IDS, cached, new)

    def test_call_limit_ends_a_pool_before_the_token_budget(self):
        new = run_schedule([], lambda call: 1)
        self.assertEqual(len(new), 2 * CFG['limits']['calls_per_task'])
        entry = pool.pool(CFG, IDS, [], new)['t/0']
        self.assertTrue(entry['complete'])
        self.assertEqual(entry['output_tokens'], 4)

    def test_out_of_order_or_overcharged_rows_are_refused(self):
        new = run_schedule([], lambda call: 5)
        with self.assertRaisesRegex(ValueError, 'invalid_call_order'):
            pool.validate_rows(CFG, IDS, [], [new[1], new[0]] + new[2:])
        bad = copy.deepcopy(new)
        bad[0]['output_tokens'] = 4
        with self.assertRaisesRegex(ValueError, 'invalid_token_charge'):
            pool.validate_rows(CFG, IDS, [], bad)
        wrong_seed = [dict(sample('t/0', 0, 3, max_new=10), seed=1)]
        with self.assertRaisesRegex(ValueError, 'cached_row_seed_or_budget'):
            pool.validate_cached(CFG, IDS, wrong_seed)


class SelectorTests(unittest.TestCase):
    def entry(self, samples, complete=True):
        return {'samples': samples, 'complete': complete, 'output_tokens': 10}

    def test_cluster_ignores_comments_docstrings_and_formatting(self):
        a = 'def f(x):\n    """Doc."""\n    return x + 1  # note\n'
        b = 'def f(x):\n    return (x+1)\n'
        c = 'def f(x):\n    return x - 1\n'
        self.assertEqual(pool.normalized_ast(a), pool.normalized_ast(b))
        chosen = pool.select(CFG, 't/0', self.entry([sample('t/0', 0, 2, c), sample('t/0', 1, 2, a), sample('t/0', 2, 2, b)]))
        self.assertEqual(chosen['s1_first_eligible']['selected_call_index'], 0)
        self.assertEqual(chosen['s2_ast_cluster']['selected_call_index'], 1)
        self.assertEqual(chosen['s2_ast_cluster']['cluster_size'], 2)

    def test_cluster_ties_go_to_the_lowest_first_index(self):
        chosen = pool.select(CFG, 't/0', self.entry([sample('t/0', 0, 2, 'def f():\n    return 1\n'),
                                                     sample('t/0', 1, 2, 'def f():\n    return 2\n')]))
        self.assertEqual(chosen['s2_ast_cluster']['selected_call_index'], 0)

    def test_incomplete_pool_fixes_only_s1(self):
        chosen = pool.select(CFG, 't/0', self.entry([sample('t/0', 0, 2, eligible=False), sample('t/0', 1, 2)], complete=False))
        self.assertEqual(chosen['s1_first_eligible']['status'], 'selected')
        self.assertEqual(chosen['s2_ast_cluster']['status'], 'generation_incomplete')
        self.assertEqual(chosen['s3_seeded_random']['status'], 'generation_incomplete')
        empty = pool.select(CFG, 't/0', self.entry([sample('t/0', 0, 2, eligible=False)], complete=False))
        self.assertEqual(empty['s1_first_eligible']['status'], 'generation_incomplete')
        done = pool.select(CFG, 't/0', self.entry([sample('t/0', 0, 2, eligible=False)]))
        self.assertEqual({v['status'] for v in done.values()}, {'no_eligible_candidate'})

    def test_s3_is_deterministic_and_among_eligible(self):
        samples = [sample('t/0', i, 2, 'def f():\n    return %d\n' % i, eligible=i != 1) for i in range(4)]
        first = pool.select(CFG, 't/0', self.entry(samples))['s3_seeded_random']
        second = pool.select(CFG, 't/0', self.entry(samples))['s3_seeded_random']
        self.assertEqual(first, second)
        self.assertIn(first['selected_call_index'], (0, 2, 3))


class GeneratorTests(unittest.TestCase):
    """Real parent artifacts (pure JSON) plus a fake backend; no model or GPU."""

    def setUp(self):
        script.configure()
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / script.CFG['run_id']

    def tearDown(self):
        self.tmp.cleanup()

    def test_prepare_reuses_parent_inputs_and_index0_samples(self):
        plan = script.prepare(out=self.out)
        self.assertEqual(len(plan['task_ids']), 48)
        self.assertEqual(plan['cached_samples'], 33)
        self.assertEqual(plan['first_new_call']['call_index'], 0)
        cached = {r['task_id'] for r in json.loads((self.out / 'cached-pool.json').read_text())}
        self.assertNotIn(plan['first_new_call']['task_id'], cached)
        script.verified(require_committed=False, out=self.out)
        with self.assertRaisesRegex(ValueError, 'prepared_plan_exists'):
            script.prepare(out=self.out)

    def test_fake_backend_generation_seals_every_pool(self):
        script.prepare(out=self.out)

        def factory():
            def backend(call, inp, deadline):
                tokens = min(1500, call['max_new_tokens'])
                raw = '```python\ndef %s(*args, **kwargs):\n    return %d\n```' % (inp['entry_point'], call['call_index'] % 2)
                return {'output_ids': [7] * (tokens - 1) + [151645], 'raw_output': raw, 'peak_vram_bytes': 0}
            return backend

        def no_exit(code):
            raise SystemExit(code)
        with patch.object(script, 'runtime_matches', lambda plan: None):
            status = script.generate(backend_factory=factory, free_mib=lambda: 12000, require_committed=False,
                                     out=self.out, exit=no_exit)
        self.assertEqual(status, 'complete')
        rows = [json.loads(l) for l in (self.out / 'generations.jsonl').read_text().splitlines()]
        cached = json.loads((self.out / 'cached-pool.json').read_text())
        self.assertFalse({(r['task_id'], r['call_index']) for r in rows} & {(r['task_id'], 0) for r in cached})
        chosen = json.loads((self.out / 'selected-decisions.json').read_text())
        self.assertEqual(len(chosen), 144)
        self.assertTrue(all(d['pool_complete'] for d in chosen))
        freeze = json.loads((self.out / 'decision-freeze.json').read_text())
        self.assertEqual((freeze['status'], freeze['complete_pools'], freeze['remaining_calls_exist']), ('complete', 48, False))
        for name in ('execution.lock', 'session-active.json', 'active-call.json', 'heartbeat.json'):
            self.assertFalse((self.out / name).exists(), name)

    def test_preflight_reports_without_writing(self):
        script.prepare(out=self.out)
        before = sorted(p.name for p in self.out.iterdir())
        with patch.object(script, 'runtime_matches', lambda plan: None), \
                patch('bigcode_budget.fingerprints', lambda: {}):
            report = script.preflight(free_mib=lambda: 8000, out=self.out)
        self.assertEqual((report['runtime'], report['checkpoint'], report['ready']), ('ok', 'ok', False))
        self.assertFalse(report['method_review_ready'])
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), before)

    def test_approve_binds_the_plan_once(self):
        plan = script.prepare(out=self.out)
        review = script.approve('owner', out=self.out)
        self.assertEqual(review['plan_sha256'], script.sha(self.out / 'plan.json'))
        self.assertTrue(review['generation_ready'])
        self.assertEqual(review['checks']['first_new_call'], plan['first_new_call'])
        with self.assertRaisesRegex(ValueError, 'method_review_exists'):
            script.approve('owner', out=self.out)

    def test_vram_guard_defers_without_a_session(self):
        script.prepare(out=self.out)
        with patch.object(script, 'runtime_matches', lambda plan: None):
            status = script.generate(backend_factory=lambda: None, free_mib=lambda: 8000, require_committed=False, out=self.out)
        self.assertEqual(status, 'deferred_insufficient_vram')
        self.assertFalse((self.out / 'session-active.json').exists())


def fake_factory():
    def backend(call, inp, deadline):
        tokens = min(1500, call['max_new_tokens'])
        raw = '```python\ndef %s(*args, **kwargs):\n    return %d\n```' % (inp['entry_point'], call['call_index'] % 2)
        return {'output_ids': [7] * (tokens - 1) + [151645], 'raw_output': raw, 'peak_vram_bytes': 0}
    return backend


class ContinuationTests(unittest.TestCase):
    """The c1 config reuses the committed interrupted run's 64 rows as a frozen prefix."""

    CONFIG = 'configs/iid-pool-development-c1.json'

    def setUp(self):
        script.configure(self.CONFIG)
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / script.CFG['run_id']

    def tearDown(self):
        self.tmp.cleanup()
        script.configure()

    def test_prepare_freezes_the_prior_rows_and_resumes_after_them(self):
        plan = script.prepare(out=self.out)
        self.assertEqual((plan['cached_samples'], plan['prior_samples'], plan['prior_output_tokens']), (33, 64, 28167))
        self.assertEqual(plan['prior_run'], 'bigcode-iid-pool-20261018')
        self.assertEqual({k: plan['first_new_call'][k] for k in ('task_id', 'call_index', 'max_new_tokens')},
                         {'task_id': 'BigCodeBench/579', 'call_index': 2, 'max_new_tokens': 3221})
        prior = json.loads((self.out / 'prior-pool.json').read_text())
        self.assertEqual(len(prior), 64)
        self.assertEqual((prior[-1]['task_id'], prior[-1]['call_index'], prior[-1]['output_tokens']), ('BigCodeBench/199', 2, 354))
        self.assertIn('scripts/keep_awake.py', plan['source_sha256'])
        script.verified(require_committed=False, out=self.out)
        prior[0]['output_tokens'] -= 1
        (self.out / 'prior-pool.json').write_text(json.dumps(prior))
        with self.assertRaisesRegex(ValueError, 'frozen_prior_changed'):
            script.verified(require_committed=False, out=self.out)

    def test_generation_continues_after_the_prior_rows_and_seals_the_whole_pool(self):
        script.prepare(out=self.out)

        def no_exit(code):
            raise SystemExit(code)
        with patch.object(script, 'runtime_matches', lambda plan: None):
            status = script.generate(backend_factory=fake_factory, free_mib=lambda: 12000, require_committed=False,
                                     out=self.out, exit=no_exit)
        self.assertEqual(status, 'complete')
        rows = [json.loads(l) for l in (self.out / 'generations.jsonl').read_text().splitlines()]
        prior = json.loads((self.out / 'prior-pool.json').read_text())
        self.assertEqual((rows[0]['task_id'], rows[0]['call_index']), ('BigCodeBench/579', 2))
        self.assertFalse({(r['task_id'], r['call_index']) for r in rows} & {(r['task_id'], r['call_index']) for r in prior})
        freeze = json.loads((self.out / 'decision-freeze.json').read_text())
        self.assertEqual((freeze['status'], freeze['complete_pools'], freeze['prior_calls'], freeze['remaining_calls_exist']),
                         ('complete', 48, 64, False))
        self.assertEqual(freeze['prior_sha256'], script.sha(self.out / 'prior-pool.json'))
        manifest = json.loads((self.out / 'pool-manifest.json').read_text())
        eligible_prior = sum(1 for r in prior if r['selection']['eligible'])
        self.assertEqual(sum(1 for m in manifest if m['call_index'] < 2), eligible_prior + 33)
        # Every task budget is spent exactly once over cached + prior + new rows.
        spent = {}
        for r in json.loads((self.out / 'cached-pool.json').read_text()) + prior + rows:
            spent[r['task_id']] = spent.get(r['task_id'], 0) + r['output_tokens']
        self.assertTrue(all(v == 4096 for v in spent.values()), sorted(spent.values())[:3])


if __name__ == '__main__':
    unittest.main()
