"""Literal and fake-backend contracts for the 8192 comparison; no model, no GPU, no program execution."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from bigcode_selected_scorer import valid_pass
import cap8192 as script
import cap8192_score as scoring
from verifier_study import cap8192 as plan
from verifier_study.bigcode_budget import seed_for

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {'reasoning_output': 20, 'pool_output_per_task': 12, 'pool_call_output': 4, 'pool_calls_per_task': 5,
          'c1_output_per_task': 6, 'max_new_calls': 100, 'max_new_output_tokens': 1000}
CFG = {'seed_namespace': 'literal', 'limits': LIMITS}
IDS = ['t/0', 't/1']


def row(call, tokens, code=None, eligible=True, reason='eligible'):
    return dict(call, output_ids=[1] * tokens, output_tokens=tokens, wall_seconds=1.0, raw_output='',
                selection={'eligible': eligible, 'reason': reason, 'code': code or 'def f():\n    return %d\n' % call['call_index']})


def c1_prefix():
    out = []
    for tid in IDS:
        for index, tokens in enumerate((4, 2)):
            out.append({'task_id': tid, 'arm': 'iid', 'call_index': index, 'seed': seed_for(CFG, tid, 'iid', index),
                        'output_tokens': tokens, 'selection': {'eligible': True, 'reason': 'eligible',
                                                               'code': 'def f():\n    return %d\n' % index}})
    return out


def drive(prefix, tokens=lambda call: call['max_new_tokens']):
    new = []
    while True:
        call = plan.next_call(CFG, IDS, prefix, new)
        if call is None:
            return new
        new.append(row(call, min(tokens(call), call['max_new_tokens'])))


class ScheduleTests(unittest.TestCase):
    def test_amendment_2_static_cache_for_thinking_only_and_a_higher_memory_floor(self):
        self.assertEqual(script.arm_settings('reasoning'), {'cache_implementation': 'static', 'disable_compile': True})
        self.assertEqual(script.arm_settings('iid'), {})  # the c1 pool backend, unchanged
        self.assertEqual(script.CFG['limits']['gpu_minimum_free_mib'], 10752)  # raised from 9216, never lowered
        settings = script.arm_settings('reasoning')
        settings['cache_implementation'] = 'dynamic'
        self.assertEqual(script.arm_settings('reasoning')['cache_implementation'], 'static')  # a copy each time

    def test_task_major_thinking_first_then_pool_to_the_ceiling(self):
        new = drive(c1_prefix())
        self.assertEqual([(r['task_id'], r['arm'], r['call_index'], r['max_new_tokens']) for r in new],
                         [('t/0', 'reasoning', 0, 20), ('t/0', 'iid', 2, 4), ('t/0', 'iid', 3, 2),
                          ('t/1', 'reasoning', 0, 20), ('t/1', 'iid', 2, 4), ('t/1', 'iid', 3, 2)])
        self.assertEqual(new[0]['seed'], seed_for(CFG, 't/0', 'reasoning', 0))
        self.assertEqual(new[1]['seed'], seed_for(CFG, 't/0', 'iid', 2))
        plan.validate_rows(CFG, IDS, c1_prefix(), new)

    def test_call_cap_ends_a_pool_before_the_token_ceiling(self):
        new = drive(c1_prefix(), tokens=lambda call: 1)
        pool = [r for r in new if r['task_id'] == 't/0' and r['arm'] == 'iid']
        self.assertEqual([r['call_index'] for r in pool], [2, 3, 4])

    def test_out_of_order_or_overcharged_rows_are_refused(self):
        new = drive(c1_prefix())
        with self.assertRaisesRegex(ValueError, 'invalid_call_order'):
            plan.validate_rows(CFG, IDS, c1_prefix(), new[1:])
        bad = [dict(new[0], output_ids=[1] * 21, output_tokens=21)]
        with self.assertRaisesRegex(ValueError, 'invalid_token_charge'):
            plan.validate_rows(CFG, IDS, c1_prefix(), bad)
        bad = [dict(new[0], output_tokens=3)]
        with self.assertRaisesRegex(ValueError, 'invalid_token_charge'):
            plan.validate_rows(CFG, IDS, c1_prefix(), bad)

    def test_lost_call_is_charged_at_its_cap_and_never_reissued(self):
        prefix = c1_prefix()
        done = drive(prefix)[:1]
        active = plan.next_call(CFG, IDS, prefix, done)
        lost = plan.lost_entry(CFG, IDS, prefix, done, active)
        self.assertEqual((lost['output_tokens'], lost['lost']), (4, True))
        after = plan.next_call(CFG, IDS, prefix + done + [lost], [])
        self.assertEqual((after['task_id'], after['call_index'], after['max_new_tokens']), ('t/0', 3, 2))
        with self.assertRaisesRegex(ValueError, 'active_call_not_next'):
            plan.lost_entry(CFG, IDS, prefix, done, dict(active, call_index=5))

    def test_lost_thinking_call_scores_unknown_and_the_pool_still_selects(self):
        prefix = c1_prefix()
        active = plan.next_call(CFG, IDS, prefix, [])
        lost = plan.lost_entry(CFG, IDS, prefix, [], active)
        rest = drive(prefix + [lost])
        chosen = {(d['task_id'], d['selector']): d for d in plan.decisions(CFG, IDS, prefix + [lost], rest)}
        self.assertEqual(chosen['t/0', 'reasoning8192']['status'], 'lost_call')
        self.assertEqual(chosen['t/1', 'reasoning8192']['status'], 'selected')
        self.assertTrue(chosen['t/0', 's2_ast_cluster']['pool_complete'])
        self.assertEqual(chosen['t/0', 's2_ast_cluster']['pool_output_tokens'], 12)

    def test_lost_pool_call_makes_s2_s3_unknown_and_keeps_an_earlier_s1(self):
        prefix = c1_prefix()
        done = drive(prefix)[:1]
        lost = plan.lost_entry(CFG, IDS, prefix, done, plan.next_call(CFG, IDS, prefix, done))
        rest = drive(prefix + done + [lost])
        chosen = {(d['task_id'], d['selector']): d for d in plan.decisions(CFG, IDS, prefix + done + [lost], rest)}
        self.assertEqual(chosen['t/0', 's2_ast_cluster']['status'], 'lost_call')
        self.assertEqual(chosen['t/0', 's3_seeded_random']['status'], 'lost_call')
        self.assertEqual((chosen['t/0', 's1_first_eligible']['status'], chosen['t/0', 's1_first_eligible']['selected_call_index']),
                         ('selected', 0))
        self.assertEqual(chosen['t/0', 's2_ast_cluster']['pool_lost_calls'], 1)
        self.assertEqual(chosen['t/1', 's2_ast_cluster']['status'], 'selected')

    def test_unclosed_thinking_is_a_failure_and_unfinished_tasks_are_incomplete(self):
        prefix = c1_prefix()
        call = plan.next_call(CFG, IDS, prefix, [])
        first = [row(call, 20, eligible=False, reason='unclosed_thinking')]
        chosen = {(d['task_id'], d['selector']): d for d in plan.decisions(CFG, IDS, prefix, first)}
        self.assertEqual((chosen['t/0', 'reasoning8192']['status'], chosen['t/0', 'reasoning8192']['reason']),
                         ('no_eligible_candidate', 'unclosed_thinking'))
        self.assertEqual(chosen['t/1', 'reasoning8192']['status'], 'generation_incomplete')
        self.assertEqual(chosen['t/0', 's2_ast_cluster']['status'], 'generation_incomplete')
        self.assertEqual(chosen['t/0', 's1_first_eligible']['status'], 'selected')

    def test_real_c1_prefix_is_complete_at_4096(self):
        rows = script.c1_rows()
        plan.validate_prefix(script.CFG, script.task_ids(), rows)
        rows[5] = dict(rows[5], output_tokens=rows[5]['output_tokens'] - 1)
        with self.assertRaisesRegex(ValueError, 'c1_prefix_not_full'):
            plan.validate_prefix(script.CFG, script.task_ids(), rows)


def mirror_root(tmp):
    """A repository view whose only writable run directories are this card's."""
    root = Path(tmp)
    try:
        os.symlink(ROOT / 'src', root / 'src')
    except OSError:  # Windows without symlink rights
        raise unittest.SkipTest('needs symlinks')
    for name in ('scripts', 'tests', 'configs', 'docker', '.github'):
        os.symlink(ROOT / name, root / name)
    (root / 'runs').mkdir()
    for name in ('bigcode-iid-pool-20261018-c1', 'bigcode-budget-development-20261010', 'bigcode-answer-budget-20261015'):
        os.symlink(ROOT / 'runs' / name, root / 'runs' / name)
    card = ROOT / script.CFG['card']
    (root / card.parent.relative_to(ROOT)).mkdir(parents=True)
    shutil.copy(card, root / script.CFG['card'])
    for name in (script.CFG['parent_config'], script.CFG['fingerprint']):
        if not (root / name).exists():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(ROOT / name, root / name)
    return root


def answer(inp, call, code_value):
    body = '```python\ndef %s(*args, **kwargs):\n    return %d\n```' % (inp['entry_point'], code_value)
    return ('<think>x</think>\n' + body) if call['arm'] == 'reasoning' else body


def factory(tokens=1500, fail_after=None, peak=0):
    count = [0]

    def make():
        def backend(call, inp, deadline):
            count[0] += 1
            if fail_after is not None and count[0] > fail_after:
                raise RuntimeError('simulated crash during a call')
            n = min(tokens, call['max_new_tokens'])
            return {'output_ids': [7] * (n - 1) + [151645], 'raw_output': answer(inp, call, call['call_index'] % 2),
                    'peak_vram_bytes': peak}
        return backend
    return make


def no_exit(code):
    raise SystemExit(code)


class GeneratorTests(unittest.TestCase):
    """Real parent and c1 artifacts (pure JSON) in a mirrored root, fake backend."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = mirror_root(self.tmp.name)
        self.patches = [patch.object(script, 'runtime_matches', lambda plan: None),
                        patch.object(script, 'git', lambda root, *args: 'mirror')]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def generate(self, k, make, **kw):
        return script.generate(k, backend_factory=make, free_mib=lambda: 12000, require_committed=False,
                               root=self.root, exit=no_exit, **kw)

    def test_prepare_reuses_the_october15_original_input_and_seed(self):
        frozen = script.prepare(1, root=self.root)
        first = frozen['first_new_call']
        ids = frozen['task_ids']
        self.assertEqual(len(ids), 48)
        self.assertEqual((first['task_id'], first['arm'], first['max_new_tokens']), (ids[0], 'reasoning', 8192))
        old = {r['task_id']: r for r in json.loads((ROOT / 'runs/bigcode-answer-budget-20261015/cached-generations.json')
                                                   .read_text()) if r['arm'] == 'reasoning' and r['call_index'] == 0}
        for line in (ROOT / 'runs/bigcode-answer-budget-20261015/recovery-01/generations.jsonl').read_text().splitlines():
            r = json.loads(line)
            if r['stage'] == 'original':
                old[r['task_id']] = r
        inputs = {i['task_id']: i for i in json.loads((script.session_dir(1, self.root) / 'inputs.json').read_text())
                  if i['arm'] == 'reasoning'}
        self.assertEqual(set(old), set(ids))
        for tid in ids:
            self.assertEqual(seed_for(script.CFG, tid, 'reasoning', 0), old[tid]['seed'])
            self.assertEqual(inputs[tid]['input_ids_sha256'], old[tid]['input_ids_sha256'])
        self.assertIn('scripts/cap8192_score.py', frozen['source_sha256'])
        script.verified(1, root=self.root)
        with self.assertRaisesRegex(ValueError, 'prepared_plan_exists'):
            script.prepare(1, root=self.root)
        with self.assertRaisesRegex(ValueError, 'earlier_session_not_closed'):
            script.prepare(2, root=self.root)

    def test_crash_charges_the_lost_call_and_the_next_session_finishes_the_schedule(self):
        script.prepare(1, root=self.root)
        with self.assertRaises(RuntimeError):
            self.generate(1, factory(fail_after=5))
        s1 = script.session_dir(1, self.root)
        self.assertTrue((s1 / 'failure.json').exists() and (s1 / 'active-call.json').exists())
        second = script.prepare(2, root=self.root)
        self.assertEqual(second['earlier_sessions'][0]['rows'], 5)
        # Call 6 was the second task's first pool call; charged at 4096 it fills that pool.
        ids = second['task_ids']
        lost = second['earlier_sessions'][0]['lost_call']
        self.assertEqual((lost['task_id'], lost['arm']), (ids[1], 'iid'))
        self.assertEqual((second['first_new_call']['task_id'], second['first_new_call']['arm']), (ids[2], 'reasoning'))
        status = self.generate(2, factory())
        self.assertEqual(status, 'schedule_complete')
        chosen = {(d['task_id'], d['selector']): d
                  for d in json.loads((script.session_dir(2, self.root) / 'selected-decisions.json').read_text())}
        self.assertEqual(chosen[ids[1], 's2_ast_cluster']['status'], 'lost_call')
        self.assertEqual(chosen[ids[1], 's1_first_eligible']['status'], 'selected')
        self.assertEqual(chosen[ids[1], 'reasoning8192']['status'], 'selected')
        freeze = json.loads((script.session_dir(2, self.root) / 'decision-freeze.json').read_text())
        self.assertTrue(freeze['schedule_complete'])
        for name in ('execution.lock', 'session-active.json', 'active-call.json', 'heartbeat.json'):
            self.assertFalse((script.session_dir(2, self.root) / name).exists(), name)
        # Changing a closed session's journal breaks every later plan.
        path = s1 / 'generations.jsonl'
        lines = [json.loads(l) for l in path.read_text().splitlines()]
        lines[0]['wall_seconds'] += 1
        path.write_text(''.join(json.dumps(r) + '\n' for r in lines))
        with self.assertRaisesRegex(ValueError, 'earlier_session'):
            script.verified(2, root=self.root)

    def test_a_call_recorded_just_before_death_is_not_charged_twice(self):
        script.prepare(1, root=self.root)
        with self.assertRaises(RuntimeError):
            self.generate(1, factory(fail_after=5))
        s1 = script.session_dir(1, self.root)
        last = json.loads((s1 / 'generations.jsonl').read_text().splitlines()[-1])
        (s1 / 'active-call.json').write_text(json.dumps({k: last[k] for k in script.CALL_KEYS}))
        second = script.prepare(2, root=self.root)
        self.assertIsNone(second['earlier_sessions'][0]['lost_call'])
        self.assertEqual((second['first_new_call']['task_id'], second['first_new_call']['arm']),
                         (second['task_ids'][1], 'iid'))

    def test_power_loss_is_closed_only_by_an_owner_reviewed_proposal(self):
        script.prepare(1, root=self.root)
        with self.assertRaises(RuntimeError):
            self.generate(1, factory(fail_after=5))
        s1 = script.session_dir(1, self.root)
        (s1 / 'failure.json').unlink()  # what a power loss leaves: journals, no closing record
        with self.assertRaisesRegex(ValueError, 'earlier_session_not_closed'):
            script.prepare(2, root=self.root)
        seal = script.propose_recovery(1, root=self.root)
        self.assertEqual(seal['rows'], 5)
        with self.assertRaisesRegex(ValueError, 'already_closed_or_proposed'):
            script.propose_recovery(1, root=self.root)
        with self.assertRaisesRegex(ValueError, 'earlier_session_not_closed'):
            script.prepare(2, root=self.root)
        review = json.loads((s1 / 'recovery-01' / 'recovery-review.json').read_text())
        review.update(status='reviewed_interrupted_partial_seal', reviewer='owner', user_authorization='test')
        (s1 / 'recovery-01' / 'recovery-review.json').write_text(json.dumps(review))
        second = script.prepare(2, root=self.root)
        self.assertEqual(second['earlier_sessions'][0]['closed_by'], 'recovery-01/recovery-review.json')
        self.assertEqual(second['earlier_sessions'][0]['lost_call']['arm'], 'iid')

    def test_refusal_before_start_leaves_no_journal(self):
        script.prepare(1, root=self.root)
        status = script.generate(1, backend_factory=factory(), free_mib=lambda: 12000, require_committed=True,
                                 root=self.root, exit=no_exit)
        self.assertEqual(status, 'refused_before_start')
        s1 = script.session_dir(1, self.root)
        self.assertTrue((s1 / 'refusals.jsonl').exists())
        self.assertFalse(script.started(s1))
        with patch('bigcode_budget.fingerprints', lambda: {}):
            report = script.preflight(1, free_mib=lambda: 12000, root=self.root)
        self.assertFalse(report['ready'])
        self.assertNotEqual(report['freeze'], 'ok')

    def test_resource_guard_stops_after_the_first_spilling_call(self):
        script.prepare(1, root=self.root)
        status = self.generate(1, factory(peak=13 * 2 ** 30))
        self.assertEqual(status, 'resource_guard_stop')
        s1 = script.session_dir(1, self.root)
        chosen = json.loads((s1 / 'selected-decisions.json').read_text())
        self.assertEqual(chosen[0]['status'], 'resource_limited')  # infrastructure, scored unknown
        self.assertEqual(len((s1 / 'generations.jsonl').read_text().splitlines()), 1)
        self.assertFalse(json.loads((s1 / 'decision-freeze.json').read_text())['schedule_complete'])
        second = script.prepare(2, root=self.root)
        self.assertEqual(second['first_new_call']['arm'], 'iid')

    def test_no_call_starts_without_room_for_its_full_soft_wall(self):
        script.prepare(1, root=self.root)
        room = script.CFG['limits']['closing_reserve_seconds'] + script.CFG['limits']['soft_call_seconds']
        with patch('verifier_study.bounded_session.BoundedSession.remaining', lambda self: room - 1):
            status = self.generate(1, factory())
        self.assertEqual(status, 'time_budget_exhausted')
        s1 = script.session_dir(1, self.root)
        self.assertFalse((s1 / 'generations.jsonl').exists())
        self.assertFalse(json.loads((s1 / 'decision-freeze.json').read_text())['schedule_complete'])

    def test_probe_gates_session_one_and_keeps_no_text(self):
        def runner_factory(peak=0, rate=12.0, tokens=8192):
            def run(input_ids, n, wall):
                segments = [{'tokens': t, 'seconds': t / rate, 'allocated_peak_bytes': peak, 'reserved_bytes': peak}
                            for t in range(512, tokens + 1, 512)]
                return {'output_tokens': tokens, 'wall_seconds': tokens / rate, 'peak_vram_bytes': peak,
                        'segments': segments}
            return lambda: run
        self.assertEqual(script.probe(runner_factory(), free_mib=lambda: 8000, root=self.root)['status'],
                         'deferred_insufficient_vram')
        report = script.probe(runner_factory(peak=9 * 2 ** 30), free_mib=lambda: 12000, root=self.root)
        self.assertTrue(report['ready'])
        self.assertEqual(report['input_tokens'], max(len(i['input_ids']) for i in json.loads(
            (ROOT / 'runs' / script.CFG['parent_run'] / 'inputs.json').read_text()) if i['arm'] == 'reasoning'))
        self.assertNotIn('raw_output', report)
        with self.assertRaisesRegex(ValueError, 'probe_already_ran'):
            script.probe(runner_factory(), free_mib=lambda: 12000, root=self.root)
        script.prepare(1, root=self.root)
        with patch('bigcode_budget.fingerprints', lambda: {}):
            self.assertTrue(script.preflight(1, free_mib=lambda: 12000, root=self.root)['probe_ready'])

    def test_slow_probe_is_not_ready(self):
        def factory_slow():
            def run(input_ids, n, wall):
                segments = [{'tokens': 512, 'seconds': 40.0, 'allocated_peak_bytes': 0, 'reserved_bytes': 0},
                            {'tokens': 1024, 'seconds': 400.0, 'allocated_peak_bytes': 0, 'reserved_bytes': 0}]
                return {'output_tokens': 1024, 'wall_seconds': 1500.0, 'peak_vram_bytes': 0, 'segments': segments}
            return run
        report = script.probe(factory_slow, free_mib=lambda: 12000, root=self.root)
        self.assertFalse(report['ready'])
        self.assertLess(min(report['segment_tokens_per_second']), 6)

    def test_vram_guard_defers_without_a_session(self):
        script.prepare(1, root=self.root)
        status = script.generate(1, backend_factory=lambda: None, free_mib=lambda: 8000, require_committed=False,
                                 root=self.root)
        self.assertEqual(status, 'deferred_insufficient_vram')
        self.assertFalse((script.session_dir(1, self.root) / 'session-active.json').exists())

    def test_approve_binds_the_plan_once(self):
        frozen = script.prepare(1, root=self.root)
        review = script.approve(1, 'owner', root=self.root)
        self.assertEqual(review['plan_sha256'], script.sha(script.session_dir(1, self.root) / 'plan.json'))
        self.assertEqual(review['checks']['first_new_call'], frozen['first_new_call'])
        with self.assertRaisesRegex(ValueError, 'method_review_exists'):
            script.approve(1, 'owner', root=self.root)

    def test_export_and_analyze_with_fake_scores(self):
        script.prepare(1, root=self.root)
        self.assertEqual(self.generate(1, factory()), 'schedule_complete')
        script.prepare(2, root=self.root)  # prepared, never started: export skips it
        pack = scoring.export(self.root)
        self.assertEqual(len(pack['payload_sha256']), 8)
        base = self.root / scoring.BASE
        enroll = json.loads((base / 'score-inputs' / 'enrollment.json').read_text())
        with self.assertRaisesRegex(ValueError, 'export_exists'):
            scoring.export(self.root)
        for index in range(8):
            batch, hidden = scoring.c1score.load_batch(base / 'score-inputs', index)
            self.assertEqual([h['task_id'] for h in hidden], [t['task_id'] for t in batch['tasks']])
            for task in batch['tasks']:
                marks = [bool(c['selected_by']) for c in task['candidates']]
                self.assertEqual(marks, sorted(marks, reverse=True))
                self.assertTrue(any('reasoning8192' in c['selected_by'] for c in task['candidates']))
        found = (ROOT / scoring.C1 / 'scoring-artifacts/batch0/scores/task-results.jsonl').read_text().splitlines()
        reference = next(r['reference'] for r in map(json.loads, found) if valid_pass(r['reference']))
        artifacts = Path(self.tmp.name) / 'artifacts'
        for batch in enroll['batches']:
            if batch['batch_index'] == 7:
                continue  # one batch missing: its tasks stay unknown
            out = artifacts / ('cap8192-%d' % batch['batch_index']) / 'scores'
            out.mkdir(parents=True)
            with (out / 'task-results.jsonl').open('w') as stream:
                for task in batch['tasks']:
                    think = task['reasoning']['code_sha256']
                    states = {c['code_sha256']: 'success' if c['code_sha256'] == think else 'failure'
                              for c in task['candidates']}
                    stream.write(json.dumps({'task_id': task['task_id'], 'reference': reference,
                                             'candidate_states': states}) + '\n')
        result = scoring.analyze(self.root, artifacts, report=Path(self.tmp.name) / 'report.md')
        acc = result['aggregate']['accuracy']
        self.assertEqual(result['diagnostics']['missing_batches'], [7])
        # 41 tasks: 48, minus batch 7, minus the preserved invalid reference.
        reasoning_known = acc['reasoning8192']['success']
        self.assertEqual(reasoning_known + acc['reasoning8192']['unknown'], 48)
        self.assertGreaterEqual(acc['reasoning8192']['unknown'], 6)
        self.assertEqual(acc['original']['success'], 4)
        self.assertEqual(acc['s2_4096']['success'], 12)
        self.assertEqual(result['diagnostics']['reasoning_calls'], 48)
        self.assertEqual(result['diagnostics']['thinking_closed'], 48)
        self.assertIn('Decision under the card', (Path(self.tmp.name) / 'report.md').read_text())


class DecisionTests(unittest.TestCase):
    def test_direction_needs_bounds_and_an_exact_test(self):
        def primary(wins, losses, unknown=1):
            known = 48 - unknown
            return {'known_wins': wins, 'known_losses': losses,
                    'paired_difference_bounds': [(wins - losses - unknown) / 48, (wins - losses + unknown) / 48]}
        self.assertEqual(scoring.decide(primary(2, 10))[0], 'pool_ahead')  # P0: p = 0.039
        self.assertAlmostEqual(scoring.decide(primary(2, 10))[1], 0.0386, places=3)
        self.assertEqual(scoring.decide(primary(5, 2))[0], 'no_detectable_difference')  # bounds > 0, p = 0.45
        self.assertEqual(scoring.decide(primary(9, 1))[0], 'reasoning_ahead')
        self.assertEqual(scoring.decide(primary(0, 0))[0], 'no_detectable_difference')


class SmokeTests(unittest.TestCase):
    def test_synthetic_payload_passes_the_container_checks(self):
        import cap8192_smoke as smoke
        with tempfile.TemporaryDirectory() as tmp:
            expected = smoke.inputs(Path(tmp) / 'inputs')
            batch, hidden = scoring.c1score.load_batch(Path(tmp) / 'inputs', 0)
        self.assertEqual(len(expected), 6)
        for task in batch['tasks']:
            self.assertEqual({c['code_sha256'] for c in task['candidates']}, set(expected[task['task_id']]))
        self.assertEqual(sum(v == 'success' for e in expected.values() for v in e.values()), 5)


if __name__ == '__main__':
    unittest.main()
