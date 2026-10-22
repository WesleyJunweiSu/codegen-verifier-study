import hashlib
import json
from pathlib import Path
import unittest

from verifier_study.stop_or_switch import budget_subset, evaluate, switched_outcome

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / 'configs/iid-pool-development-c1.json').read_text())


def sample(i, tokens, code=None):
    return {'call_index': i, 'output_tokens': tokens,
            'selection': {'eligible': code is not None, 'code': code}}


def sha(code):
    return hashlib.sha256(code.encode()).hexdigest()


A = 'def f(x):\n    return x + 1\n'
B = 'def f(x):\n    return x - 1\n'


class StopOrSwitchTests(unittest.TestCase):
    def test_budget_subset_fits_cuts_and_incomplete(self):
        s = [sample(0, 1000, A), sample(1, 1500, B), sample(2, 900, A)]
        subset, charged, ok = budget_subset(s, 3072, True)
        self.assertEqual(([x['call_index'] for x in subset], charged, ok), ([0, 1], 3072, True))
        subset, charged, ok = budget_subset(s, 3400, True)
        self.assertEqual(([x['call_index'] for x in subset], charged, ok), ([0, 1, 2], 3400, True))
        subset, charged, ok = budget_subset(s, 5000, False)
        self.assertEqual((charged, ok), (3400, False))
        subset, charged, ok = budget_subset(s, 5000, True)
        self.assertEqual((charged, ok), (3400, True))

    def test_switched_outcome_uses_s2_on_subset_only(self):
        # Full pool: B twice beats A once; within 2100 tokens only A and one B fit -> tie -> lowest index (A).
        s = [sample(0, 1000, A), sample(1, 1000, B), sample(2, 1000, B)]
        states = {sha(A): 'success', sha(B): 'failure'}
        outcome, detail = switched_outcome(CFG, 'BigCodeBench/1', s, 2100, True, states)
        self.assertEqual((outcome, detail['selected_call_index']), ('success', 0))
        outcome, detail = switched_outcome(CFG, 'BigCodeBench/1', s, 3072, True, states)
        self.assertEqual((outcome, detail['selected_call_index']), ('failure', 1))

    def test_switched_outcome_unknowns_and_failures(self):
        s = [sample(0, 500, A)]
        self.assertEqual(switched_outcome(CFG, 'BigCodeBench/657', s, 3072, True, {sha(A): 'success'})[0], 'unknown')
        self.assertEqual(switched_outcome(CFG, 'BigCodeBench/1', s, 3072, False, {sha(A): 'success'})[0], 'unknown')
        self.assertEqual(switched_outcome(CFG, 'BigCodeBench/1', s, 3072, True, {})[0], 'unknown')
        self.assertEqual(switched_outcome(CFG, 'BigCodeBench/1', [sample(0, 4000, A)], 3072, True, {sha(A): 'success'})[0], 'failure')

    def test_evaluate_continue_is_reserved_and_contrasts(self):
        ids = ['T/1', 'T/2', 'T/3']
        cell = lambda o: {'outcome': o, 'reason': 'x'}
        anchors = {'T/1': {'reserved': cell('failure'), 'original': cell('failure'), 'pool_s2': cell('success')},
                   'T/2': {'reserved': cell('success'), 'original': cell('failure'), 'pool_s2': cell('failure')},
                   'T/3': {'reserved': cell('unknown'), 'original': cell('failure'), 'pool_s2': cell('failure')}}
        pools = {t: {'samples': [sample(0, 800, A)], 'complete': True} for t in ids}
        states = {'T/1': {sha(A): 'success'}, 'T/2': {sha(A): 'failure'}, 'T/3': {sha(A): 'failure'}}
        result = evaluate(CFG, ids, {'T/1': True}, anchors, pools, states, 1024, reserved_tokens={'T/2': 3500, 'T/3': 4096})
        rows = {r['task_id']: r for r in result['rows']}
        self.assertEqual(rows['T/1']['arms']['policy']['outcome'], 'success')
        self.assertEqual(rows['T/1']['output_tokens'], 1024 + 800)
        self.assertEqual(rows['T/2']['arms']['policy'], anchors['T/2']['reserved'])
        primary = result['contrasts']['policy_minus_reserved']
        self.assertEqual((primary['known_wins'], primary['known_losses']), (1, 0))
        self.assertEqual(primary['worst_case_bounds'], [1 / 3, 1 / 3])
        self.assertEqual(result['switched_tasks'], 1)

    def test_runner_pending_or_saved_report_matches(self):
        from stop_or_switch import OUT_JSON, analyse
        result = analyse()
        if result['status'] == 'pending_input':
            self.assertTrue(result['missing'])
            return
        self.assertEqual((ROOT / OUT_JSON).read_text(encoding='utf-8'), json.dumps(result, indent=1, sort_keys=True) + '\n')
        primary = [r for r in result['results'] if r['primary']][0]
        self.assertEqual(primary['decision_time'], 1024)
        self.assertEqual(sum(primary['accuracy']['policy'].values()), 48)


if __name__ == '__main__':
    unittest.main()


class RealFormatIntegrationTest(unittest.TestCase):
    """Runner on real phase-1 traces, real October15 anchors and the real c1 prefix pool,
    with a fabricated c1 seal, no new rows and invented candidate states (format check only)."""

    def test_runner_end_to_end_on_real_formats(self):
        import shutil
        import tempfile
        from stop_or_switch import analyse
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = json.loads((ROOT / 'configs/stop-or-switch-development.json').read_text())
            survival = json.loads((ROOT / config['survival_config']).read_text())
            for rel in ['configs/stop-or-switch-development.json', config['survival_config'], config['pool_config'],
                        config['anchor_matrix'], config['anchor_generations'], 'src/verifier_study/stop_or_switch.py'] + \
                       [s['path'] for s in survival['sources']]:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                if not (root / rel).exists():
                    shutil.copy(ROOT / rel, root / rel)  # copy, not symlink: Windows hosts run these tests too
            run = root / config['pool_run']
            run.mkdir(parents=True)
            for name in ('cached-pool.json', 'prior-pool.json'):
                shutil.copy(ROOT / config['pool_run'] / name, run / name)
            (run / 'decision-freeze.json').write_text('{}')
            (run / 'generations.jsonl').write_text('')
            anchors = json.loads((ROOT / config['anchor_matrix']).read_text())
            (run / 'development-task-matrix.json').write_text(json.dumps(
                [{'task_id': a['task_id'], 'arms': {'s2_ast_cluster': {'outcome': 'failure'}}} for a in anchors]))
            states = {}
            for row in json.loads((run / 'cached-pool.json').read_text()) + json.loads((run / 'prior-pool.json').read_text()):
                if row['selection'].get('eligible'):
                    states.setdefault(row['task_id'], {})[sha(row['selection']['code'])] = 'success'
            batch = run / 'scoring-artifacts/batch0/scores'
            batch.mkdir(parents=True)
            (batch / 'task-results.jsonl').write_text(''.join(json.dumps({'task_id': t, 'candidate_states': s}) + '\n' for t, s in states.items()))
            result = analyse(root)
            self.assertEqual(result['status'], 'analysed')
            for r in result['results']:
                self.assertEqual(r['tasks'], 48)
                self.assertEqual(sum(r['accuracy']['policy'].values()), 48)
                continued = [x for x in r['rows'] if x['branch'] == 'continue']
                self.assertTrue(all(x['arms']['policy'] == x['arms']['reserved'] for x in continued))


class SealedPoolConsistencyTest(unittest.TestCase):
    """At the full 4096 budget the subset S2 must reproduce the sealed c1 S2 decision (no scores read)."""

    def test_full_budget_reproduces_sealed_s2(self):
        from verifier_study.iid_pool import pool, select
        run = ROOT / 'runs/bigcode-iid-pool-20261018-c1'
        if not (run / 'decision-freeze.json').exists():
            self.skipTest('c1 not sealed')
        ids = [r['task_id'] for r in json.loads((ROOT / 'runs/bigcode-answer-budget-20261015/development-task-matrix.json').read_text())]
        rows = [json.loads(l) for l in (run / 'generations.jsonl').read_text().splitlines() if l.strip()]
        pools = pool(CFG, ids, json.loads((run / 'cached-pool.json').read_text()), json.loads((run / 'prior-pool.json').read_text()) + rows)
        sealed = {d['task_id']: d for d in json.loads((run / 'selected-decisions.json').read_text()) if d['selector'] == 's2_ast_cluster'}
        for tid in ids:
            subset, _, determined = budget_subset(pools[tid]['samples'], 4096, pools[tid]['complete'])
            self.assertTrue(determined)
            choice = select(CFG, tid, {'samples': subset, 'complete': True})['s2_ast_cluster']
            self.assertEqual(choice['selected_call_index'], sealed[tid]['selected_call_index'], tid)
