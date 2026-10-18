"""Complete-pool scoring contracts: literal plans, fake programs, no Docker or hidden data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import iid_pool as gen
import iid_pool_score as scorer
from verifier_study import iid_pool_scoring as scoring
from verifier_study.iid_pool_scoring import ORACLE, SELECTORS, code_sha

IDS = ['T/%d' % i for i in range(48)]
PASS = {'worker_exit_code': 0, 'outer_watchdog_fired': False, 'live_group_after_cleanup': [], 'raw_status': 'pass',
        'suite_counts': {'suite_completed': True, 'loaded': 1, 'tests_run': 1, 'stopped': 1, 'failures': 0, 'errors': 0,
                         'skipped': 0, 'expected_failures': 0, 'unexpected_successes': 0}}
FAIL = dict(PASS, raw_status='fail')


def literal_plan(codes_by_task, complete=True):
    """codes_by_task: tid -> list of eligible code strings by call index; S1 first, S2 = S1, S3 = last."""
    decisions, manifest = [], []
    for tid in IDS:
        codes = codes_by_task.get(tid, [])
        for index, code in enumerate(codes):
            manifest.append({'task_id': tid, 'call_index': index, 'code_sha256': code_sha(code), 'code': code})
        picks = {'s1_first_eligible': codes[0] if codes else None, 's2_ast_cluster': codes[0] if codes else None,
                 's3_seeded_random': codes[-1] if codes else None}
        for name in SELECTORS:
            code = picks[name] if complete or name == 's1_first_eligible' else None
            status = 'selected' if code else ('no_eligible_candidate' if complete else 'generation_incomplete')
            decisions.append({'task_id': tid, 'selector': name, 'pool_complete': complete, 'status': status, 'code': code})
    return scoring.batches(IDS, {t: 'task_func' for t in IDS}, decisions, manifest)


class PlanTests(unittest.TestCase):
    def test_eight_batches_deduplicate_and_put_selected_first(self):
        plan = literal_plan({'T/0': ['a = 1\n', 'b = 2\n', 'a = 1\n', 'c = 3\n']})
        self.assertEqual([len(b['tasks']) for b in plan], [6] * 8)
        task = plan[0]['tasks'][0]
        self.assertEqual([c['code'] for c in task['candidates']], ['a = 1\n', 'c = 3\n', 'b = 2\n'])
        self.assertEqual(task['candidates'][0]['call_indexes'], [0, 2])
        self.assertEqual(task['candidates'][0]['selected_by'], ['s1_first_eligible', 's2_ast_cluster'])
        order = scoring.schedule(plan[0])
        self.assertEqual(order[:3], [('T/0', 'reference'), ('T/0', code_sha('a = 1\n')), ('T/0', code_sha('c = 3\n'))])
        self.assertEqual(order[-1], ('T/0', code_sha('b = 2\n')))  # unselected pool members run last

    def test_selected_code_must_come_from_the_pool(self):
        decisions = [{'task_id': t, 'selector': s, 'pool_complete': True, 'status': 'selected', 'code': 'x = 1\n'}
                     for t in IDS for s in SELECTORS]
        with self.assertRaisesRegex(ValueError, 'selected_code_not_in_pool'):
            scoring.batches(IDS, {t: 'f' for t in IDS}, decisions, [])

    def test_outcome_rules(self):
        task = literal_plan({'T/0': ['a = 1\n', 'b = 2\n']})[0]['tasks'][0]
        a, b = code_sha('a = 1\n'), code_sha('b = 2\n')
        self.assertEqual(scoring.task_outcomes(task, True, {a: 'failure', b: 'success'}),
                         {'s1_first_eligible': 'failure', 's2_ast_cluster': 'failure', 's3_seeded_random': 'success', ORACLE: 'success'})
        self.assertEqual(scoring.task_outcomes(task, True, {a: 'failure', b: 'failure'})[ORACLE], 'failure')
        self.assertEqual(scoring.task_outcomes(task, True, {a: 'failure'})[ORACLE], 'unknown')  # b never ran
        self.assertEqual(set(scoring.task_outcomes(task, False, {a: 'success'}).values()), {'unknown'})
        empty = literal_plan({})[0]['tasks'][0]
        self.assertEqual(set(scoring.task_outcomes(empty, True, {}).values()), {'failure'})
        partial = literal_plan({'T/0': ['a = 1\n']}, complete=False)[0]['tasks'][0]
        self.assertEqual(scoring.task_outcomes(partial, True, {a: 'failure'}),
                         {'s1_first_eligible': 'failure', 's2_ast_cluster': 'unknown', 's3_seeded_random': 'unknown', ORACLE: 'unknown'})

    def test_aggregate_bounds_and_primary_contrast(self):
        rows = [{'task_id': t, 'outcomes': {'original': 'failure', 'no_trace': 'failure', 's1_first_eligible': 'failure',
                                             's2_ast_cluster': 'success' if i < 6 else 'failure', 's3_seeded_random': 'failure',
                                             ORACLE: 'unknown' if i == 47 else 'success'}} for i, t in enumerate(IDS)]
        result = scoring.aggregate(IDS, rows)
        primary = result['contrasts']['original_minus_s2_ast_cluster']
        self.assertEqual(primary['role'], 'primary')
        self.assertEqual((primary['known_wins'], primary['known_losses'], primary['known_pairs']), (0, 6, 48))
        self.assertEqual(primary['paired_point_estimate'], -6 / 48)
        self.assertEqual(result['accuracy'][ORACLE]['bounds'], [47 / 48, 1.0])
        with self.assertRaisesRegex(ValueError, 'frozen_bootstrap_required'):
            scoring.aggregate(IDS, rows, seed=1)


class EndToEndTests(unittest.TestCase):
    """Fake generation -> seal audit -> payloads -> fake Docker scoring -> frozen analysis."""

    CONFIG = 'configs/iid-pool-development.json'

    def setUp(self):
        gen.configure(self.CONFIG)
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / gen.CFG['run_id']
        gen.prepare(out=self.out)
        (self.out / 'method-review.json').write_text('{"generation_ready": true}\n')

        def factory():
            def backend(call, inp, deadline):
                tokens = min(1500, call['max_new_tokens'])
                raw = '```python\ndef %s(*a):\n    return %d\n```' % (inp['entry_point'], call['call_index'] % 2)
                return {'output_ids': [7] * (tokens - 1) + [151645], 'raw_output': raw, 'peak_vram_bytes': 0}
            return backend

        def no_exit(code):
            raise SystemExit(code)
        with patch.object(gen, 'runtime_matches', lambda plan: None):
            gen.generate(backend_factory=factory, free_mib=lambda: 12000, require_committed=False, out=self.out, exit=no_exit)

    def tearDown(self):
        self.tmp.cleanup()
        gen.configure()

    def test_sealed_pool_scores_and_aggregates(self):
        verified = scorer.verify_generation(out=self.out, config=self.CONFIG)
        release = {'anchor_bindings_sha256': {}, 'dataset_source_sha256': 'x', 'parent_cache_sha256': {}}
        enrollment = scorer.expected_enrollment(verified, release)
        ids = verified['plan']['task_ids']
        hidden = [{'task_id': t, 'code_prompt': '', 'canonical_solution': 'REF', 'test_code': 'TEST'} for t in ids]
        folder = self.out / 'score-inputs'
        scorer.write_payloads(folder, enrollment, hidden, release)
        self.assertEqual(json.loads((self.out / 'scoring-dispatch-intent.json').read_text())['batches'], list(range(8)))

        def evaluate(code, test, entry):
            return PASS if code == 'REF' or 'return 1' in code else FAIL
        rows, runs = [], 0
        with patch.object(scorer.base, 'require_container', lambda: None):
            for index in range(8):
                batch, rows_hidden = scorer.load_batch(folder, index)
                results, summary = scorer.score_batch(batch, rows_hidden, Path(self.tmp.name) / ('b%d' % index), evaluate)
                rows += [{'task_id': r['task_id'], 'outcomes': r['outcomes']} for r in results]
                runs += summary['program_runs']
        self.assertLessEqual(runs, 600)
        anchors = json.loads((gen.ROOT / 'runs/bigcode-answer-budget-20261015/development-task-matrix.json').read_text())
        result = scoring.aggregate(ids, scoring.merge_anchor(ids, anchors, rows))
        by = {r['task_id']: r['outcomes'] for r in result['task_results']}
        self.assertEqual(set(by['BigCodeBench/657'].values()), {'unknown'})
        others = [o for t, o in by.items() if t != 'BigCodeBench/657']
        self.assertTrue(all(o[ORACLE] == 'success' for o in others))  # every pool has a 'return 1' sample
        self.assertTrue(all(o['s1_first_eligible'] == 'failure' for o in others))  # index 0 returns 0

    def test_tampered_decisions_are_refused(self):
        path = self.out / 'selected-decisions.json'
        chosen = json.loads(path.read_text())
        chosen[0]['selected_call_index'] = 99
        path.write_text(json.dumps(chosen))
        with self.assertRaisesRegex(ValueError, 'seal_binding_changed|decision_replay_mismatch'):
            scorer.verify_generation(out=self.out, config=self.CONFIG)


class ContinuationEndToEndTests(EndToEndTests):
    """Same pipeline on the c1 config: the 64 frozen prior rows are part of the verified pool."""

    CONFIG = 'configs/iid-pool-development-c1.json'

    def test_release_names_the_continuation_run(self):
        self.assertEqual((scorer.RUN, scorer.CONFIG), ('bigcode-iid-pool-20261018-c1', self.CONFIG))
        self.assertIn('runs/bigcode-iid-pool-20261018-c1/experiment-card.md', scorer.REQUIRED_SOURCES)

    def test_prior_rows_are_bound_and_replayed(self):
        verified = scorer.verify_generation(out=self.out, config=self.CONFIG)
        self.assertEqual(verified['seal']['prior_calls'], 64)
        self.assertIn('runs/bigcode-iid-pool-20261018-c1/prior-pool.json', verified['bindings'])
        prior_eligible = {(r['task_id'], r['call_index']) for r in gen.prior_rows(self.out) if r['selection']['eligible']}
        in_manifest = {(m['task_id'], m['call_index']) for m in verified['manifest']}
        self.assertTrue(prior_eligible <= in_manifest)
        path = self.out / 'prior-pool.json'
        prior = json.loads(path.read_text())
        prior[5]['selection']['code'] = 'x = 1\n'
        path.write_text(json.dumps(prior))
        with self.assertRaisesRegex(ValueError, 'frozen_prior_changed'):
            scorer.verify_generation(out=self.out, config=self.CONFIG)


if __name__ == '__main__':
    unittest.main()
