"""Saved-artifact audit of the iid pool scoring: fake generation and fake Docker records, no hidden data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import analyze_iid_pool as analysis
import iid_pool as gen
import iid_pool_score as scorer
from verifier_study.iid_pool_scoring import ORACLE, SELECTORS

CONFIG = 'configs/iid-pool-development-c1.json'
PASS = {'worker_exit_code': 0, 'outer_watchdog_fired': False, 'live_group_after_cleanup': [], 'raw_status': 'pass',
        'suite_counts': {'suite_completed': True, 'loaded': 1, 'tests_run': 1, 'stopped': 1, 'failures': 0, 'errors': 0,
                         'skipped': 0, 'expected_failures': 0, 'unexpected_successes': 0}}
FAIL = dict(PASS, raw_status='fail')
WORKFLOW, COMMIT = '77', 'b' * 40


def evaluate(code, test, entry):
    return PASS if code == 'REF' or 'return 1' in code else FAIL


def container_files(folder, index):
    analysis.save(folder / 'job-metadata.json', {
        'GITHUB_SHA': COMMIT, 'GITHUB_RUN_ID': WORKFLOW, 'GITHUB_RUN_ATTEMPT': '1',
        'GITHUB_REPOSITORY': 'WesleyJunweiSu/codegen-verifier-study', 'INPUT_RUN': 'bigcode-iid-pool-20261018-c1',
        'GITHUB_WORKFLOW_REF': 'WesleyJunweiSu/codegen-verifier-study/.github/workflows/iid-pool-score.yml@refs/heads/main'})
    analysis.save(folder / 'runtime.json', {'batch_index': index, 'driver_seconds': 2400, 'max_attempts': 1, 'max_program_runs': 75,
                                            'isolation': {'uid': 65534, 'cap_effective': '0000000000000000', 'no_new_privileges': '1'}})
    analysis.save(folder / 'pin-audit.json', {'mismatches': {}})
    analysis.save(folder / 'container-inspect.json', [{'HostConfig': {
        'NetworkMode': 'none', 'ReadonlyRootfs': True, 'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges'],
        'Memory': 3 * 1024 ** 3, 'MemorySwap': 3 * 1024 ** 3, 'NanoCpus': 2 * 10 ** 9, 'PidsLimit': 128, 'Privileged': False},
        'Config': {'User': '65534:65534'}, 'Mounts': [{'Destination': '/inputs', 'RW': False}, {'Destination': '/output', 'RW': True}]}])


def archive(folder, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w') as z:
        for item in sorted(folder.rglob('*')):
            if item.is_file() and item.name != 'workflow.json':
                z.write(item, item.relative_to(folder).as_posix())


class SavedIidPoolAudit(unittest.TestCase):
    """Fake c1 generation -> payloads -> fake scored artifacts -> import -> audit and frozen analysis."""

    def setUp(self):
        gen.configure(CONFIG)
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.out = base / gen.CFG['run_id']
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
        verified = scorer.verify_generation(out=self.out, config=CONFIG)
        release = {'anchor_bindings_sha256': {}, 'dataset_source_sha256': 'x', 'parent_cache_sha256': {}}
        hidden = [{'task_id': t, 'code_prompt': '', 'canonical_solution': 'REF', 'test_code': 'TEST'} for t in verified['plan']['task_ids']]
        scorer.write_payloads(self.out / 'score-inputs', scorer.expected_enrollment(verified, release), hidden, release)
        self.artifacts, self.archives = base / 'artifacts', base / 'archives'

    def tearDown(self):
        self.tmp.cleanup()
        gen.configure()

    def score(self, clocks=None):
        for index in range(8):
            folder = self.artifacts / ('batch%d' % index)
            batch, hidden = scorer.load_batch(self.out / 'score-inputs', index)
            clock = (clocks or {}).get(index, lambda: 0)
            with patch.object(scorer.base, 'require_container', lambda: None):
                scorer.score_batch(batch, hidden, folder / 'scores', evaluate, clock=clock)
            container_files(folder, index)
            archive(folder, self.archives / ('iid-pool-%s-%d.zip' % (WORKFLOW, index)))
            analysis.save(folder / 'workflow.json', {'workflow_id': WORKFLOW, 'source_commit': COMMIT})

    def run_analysis(self, **extra):
        return analysis.analyze(WORKFLOW, COMMIT, out=self.out, config=CONFIG, artifacts=self.artifacts,
                                archive_dir=self.archives, require_committed=False, **extra)

    def test_full_audit_recomputes_outcomes_and_writes_report(self):
        self.score()
        report = Path(self.tmp.name) / 'report.md'
        result, cost, audit = self.run_analysis(report=report)
        by = {r['task_id']: r['outcomes'] for r in result['aggregate']['task_results']}
        self.assertEqual(set(by['BigCodeBench/657'].values()), {'unknown'})
        others = [o for t, o in by.items() if t != 'BigCodeBench/657']
        self.assertTrue(all(o[ORACLE] == 'success' for o in others))
        self.assertTrue(all(o['s1_first_eligible'] == 'failure' for o in others))
        self.assertTrue(result['all_scoring_rows_received'] and audit['passed'])
        self.assertEqual(cost['recorded_program_runs'], 47 + cost['candidate_runs'])  # one reference per task except 657
        self.assertEqual(result['generation']['sources']['prior_interrupted_run']['calls'], 64)
        self.assertEqual(len(result['generation']['prior_sleep_truncated_calls']), 1)
        text = report.read_text(encoding='utf-8')
        self.assertIn('original_minus_s2_ast_cluster (primary)', text)
        self.assertIn('not confidence intervals', text)
        self.assertIn('diagnostic, not a selected accuracy', text)
        matrix = json.loads((self.out / 'development-task-matrix.json').read_text())
        self.assertEqual(len(matrix), 48)
        self.assertEqual(set(matrix[0]['arms']), {'original', 'no_trace', ORACLE} | set(SELECTORS))

    def test_budget_exhausted_batch_keeps_unrun_candidates_unknown(self):
        ticks = iter(range(0, 10 ** 6, 400))
        self.score(clocks={0: lambda: min(next(ticks), 2400)})  # batch 0 runs out of its 2400 s after a few programs
        result, cost, _ = self.run_analysis()
        self.assertLess(cost['batches'][0]['recorded_program_runs'], 6)
        self.assertGreater(result['unscored_candidates'], 0)
        first = result['aggregate']['task_results'][0]['outcomes']
        self.assertIn('unknown', first.values())

    def test_tampered_records_are_refused(self):
        self.score()
        scores = self.artifacts / 'batch1' / 'scores'
        cases = [
            (scores / 'task-results.jsonl', lambda rows: rows[0]['outcomes'].update(s1_first_eligible='success'), 'classification_mismatch'),
            (scores / 'task-results.jsonl', lambda rows: rows[0]['candidate_states'].update({k: 'success' for k in rows[0]['candidate_states']}), 'candidate_state_mismatch'),
            (scores / 'program-002.json', lambda p: p.update(code_sha256='0' * 64), 'program_code_binding'),
            (scores / 'program-001.json', lambda p: p.update(test_code_sha256='0' * 64), 'program_test_binding'),
        ]
        for path, mutate, error in cases:
            original = path.read_bytes()
            if path.suffix == '.jsonl':
                rows = [json.loads(x) for x in original.decode().splitlines() if x]
                mutate(rows)
                path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
            else:
                record = json.loads(original)
                mutate(record)
                path.write_text(json.dumps(record))
            with self.subTest(error=error):
                # Tampering after import changes bytes, so either the archive check or the semantic check refuses.
                with self.assertRaisesRegex(ValueError, error + '|imported_file_changed'):
                    self.run_analysis()
                with self.assertRaisesRegex(ValueError, error):
                    batch, hidden = scorer.load_batch(self.out / 'score-inputs', 1)
                    analysis.audit_batch(self.artifacts / 'batch1', batch, hidden, 'bigcode-iid-pool-20261018-c1', WORKFLOW, COMMIT)
            path.write_bytes(original)
        result, _, _ = self.run_analysis()
        self.assertTrue(result['all_scoring_rows_received'])

    def test_provenance_and_missing_batch(self):
        self.score()
        batch, hidden = scorer.load_batch(self.out / 'score-inputs', 0)
        with self.assertRaisesRegex(ValueError, 'import_provenance'):
            analysis.audit_batch(self.artifacts / 'batch0', batch, hidden, 'bigcode-iid-pool-20261018-c1', '78', COMMIT)
        with self.assertRaisesRegex(ValueError, 'job_input_run'):
            analysis.audit_batch(self.artifacts / 'batch0', batch, hidden, 'other-run', WORKFLOW, COMMIT)
        (self.artifacts / 'batch7' / 'workflow.json').unlink()
        with self.assertRaisesRegex(ValueError, 'all_eight_artifacts_required'):
            self.run_analysis()

    def test_out_of_order_execution_is_refused(self):
        self.score()
        scores = self.artifacts / 'batch2' / 'scores'
        one, two = json.loads((scores / 'program-001.json').read_text()), json.loads((scores / 'program-002.json').read_text())
        one['program_index'], two['program_index'] = 2, 1
        (scores / 'program-001.json').write_text(json.dumps(two))
        (scores / 'program-002.json').write_text(json.dumps(one))
        batch, hidden = scorer.load_batch(self.out / 'score-inputs', 2)
        with self.assertRaisesRegex(ValueError, 'execution_order_not_frozen_schedule|reference_journal_mismatch'):
            analysis.audit_batch(self.artifacts / 'batch2', batch, hidden, 'bigcode-iid-pool-20261018-c1', WORKFLOW, COMMIT)


if __name__ == '__main__':
    unittest.main()
