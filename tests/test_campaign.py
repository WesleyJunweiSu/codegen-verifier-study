"""Campaign runner contracts on a mirrored root with a fake backend, fake git and no subprocess."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import campaign
import cap8192 as script
from test_cap8192 import factory, mirror_root, no_exit
from verifier_study.journal import sha

BIG, SMALL = 10 ** 6, 0


class FakeRepo:
    def __init__(self, root):
        self.root, self.commits, self.pushes = Path(root), [], []

    def committed_sha(self, name):
        return sha(self.root / name)

    def commit(self, paths, message):
        self.commits.append((tuple(paths), message))
        return True

    def push(self, branch):
        self.pushes.append(branch)
        return None


def probe_runner(ready=True):
    def run(input_ids, n, wall):
        rate = 12.0 if ready else 3.0
        segments = [{'tokens': t, 'seconds': t / rate, 'allocated_peak_bytes': 0, 'reserved_bytes': 0}
                    for t in range(512, n + 1, 512)]
        return {'output_tokens': n, 'wall_seconds': n / rate, 'peak_vram_bytes': 9 * 2 ** 30, 'segments': segments}
    return lambda: run


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = mirror_root(self.tmp.name)
        self.repo = FakeRepo(self.root)
        self.calls_per_session = BIG
        self.backend = factory()
        self.during_generate = None
        self.exit_code = 0
        self.patches = [patch.object(script, 'runtime_matches', lambda plan: None),
                        patch.object(script, 'git', lambda root, *args: 'mirror'),
                        patch.object(script, 'preflight', self.preflight),
                        patch('verifier_study.bounded_session.BoundedSession.remaining', self.remaining())]
        for item in self.patches:
            item.start()
        self.probe_ready = True

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def remaining(self):
        test = self

        def remaining(session):
            return BIG if len(session.records) < test.calls_per_session else SMALL
        return remaining

    def preflight(self, k, root=None, free_mib=None):
        script.verified(k, False, root)
        return {'ready': True, 'session': k}

    def command(self, argv, root):
        """Stands in for the subprocesses: the probe, and generate under launch_bounded."""
        if 'probe' in argv:
            script.probe(probe_runner(self.probe_ready), free_mib=lambda: 12000, root=root)
            return 0
        k = int(argv[argv.index('--session') + 1])
        if self.during_generate:
            self.during_generate(k)
        try:
            script.generate(k, backend_factory=self.backend, free_mib=lambda: 12000, require_committed=False,
                            root=root, exit=no_exit)
            return self.exit_code
        except Exception as exc:  # what launch_bounded records for a crash
            run = script.session_dir(k, root)
            if not (run / 'failure.json').exists():
                script.save(run / 'failure.json', {'type': 'WorkerExitedWithoutRecord', 'error': str(exc)})
            return 1

    def run_campaign(self, **kw):
        return campaign.run(self.root, repo=self.repo, command=self.command, **kw)

    def log(self):
        spec = campaign.load_spec(self.root)
        return [json.loads(l) for l in (campaign.campaign_dir(spec, self.root) / 'campaign-log.jsonl').read_text().splitlines()]

    def test_one_approval_runs_probe_and_chains_sessions_to_the_end(self):
        approval = campaign.approve('owner', self.root)
        self.assertIn('scripts/cap8192.py', approval['source_sha256'])
        self.assertIn('scripts/campaign.py', approval['source_sha256'])
        self.calls_per_session = 100  # session 1 runs out of time after 100 calls; session 2 finishes
        result = self.run_campaign()
        self.assertEqual((result['reason'], result['session'], result.get('done')), ('schedule_complete', 2, True))
        self.assertEqual(campaign.session_status(script, 1, self.root), 'time_budget_exhausted')
        self.assertEqual(campaign.session_status(script, 2, self.root), 'schedule_complete')
        review = json.loads((script.session_dir(2, self.root) / 'method-review.json').read_text())
        self.assertEqual(review['approved_by'], 'owner')
        self.assertIn('campaign_approval_sha256', review['basis'])
        steps = [e['step'] for e in self.log()]
        self.assertEqual(steps[:3], ['start', 'probe_start', 'probe_end'])
        self.assertEqual(steps.count('generate_end'), 2)
        self.assertGreaterEqual(len(self.repo.pushes), 5)
        self.assertEqual(set(self.repo.pushes), {'campaign/bigcode-cap8192-20261022'})
        self.assertFalse(any('campaign.lock' in p for paths, _ in self.repo.commits for p in paths))
        spec = campaign.load_spec(self.root)
        self.assertFalse((campaign.campaign_dir(spec, self.root) / 'campaign.lock').exists())

    def test_guard_stop_waits_for_the_owner(self):
        campaign.approve('owner', self.root)
        self.backend = factory(peak=13 * 2 ** 30)
        result = self.run_campaign()
        self.assertEqual((result['reason'], result['status']), ('session_needs_owner', 'resource_guard_stop'))
        self.assertFalse(script.session_dir(2, self.root).exists())

    def test_crash_stops_and_a_rerun_does_not_touch_the_failed_session(self):
        campaign.approve('owner', self.root)
        self.backend = factory(fail_after=3)
        result = self.run_campaign()
        self.assertEqual(result['reason'], 'session_needs_owner')
        self.assertTrue(result['status'].startswith('failure'))
        again = self.run_campaign()
        self.assertEqual((again['reason'], again['session']), ('session_needs_owner', 1))
        self.assertFalse(script.session_dir(2, self.root).exists())

    def test_probe_failure_prepares_nothing(self):
        campaign.approve('owner', self.root)
        self.probe_ready = False
        self.assertEqual(self.run_campaign()['reason'], 'probe_not_ready')
        self.assertFalse(script.session_dir(1, self.root).exists())

    def test_owner_stop_lets_the_current_session_finish(self):
        campaign.approve('owner', self.root)
        self.calls_per_session = 50
        spec = campaign.load_spec(self.root)

        def request_stop(k):
            if k == 1:
                script.save(campaign.campaign_dir(spec, self.root) / 'STOP.json', {'requested_utc': campaign.utc()})
        self.during_generate = request_stop
        result = self.run_campaign()
        self.assertEqual((result['reason'], result['session']), ('owner_stop_requested', 2))
        self.assertEqual(campaign.session_status(script, 1, self.root), 'time_budget_exhausted')
        self.during_generate = None
        self.assertEqual(self.run_campaign(through_session=2)['reason'], 'through_session_reached')  # old request

    def test_changed_source_or_missing_approval_refuses_to_start(self):
        with self.assertRaisesRegex(ValueError, 'campaign_not_approved'):
            self.run_campaign()
        campaign.approve('owner', self.root)
        spec = campaign.load_spec(self.root)
        path = campaign.campaign_dir(spec, self.root) / 'campaign-approval.json'
        approval = json.loads(path.read_text())
        approval['source_sha256']['scripts/cap8192.py'] = '0' * 64
        path.write_text(json.dumps(approval))
        with self.assertRaisesRegex(ValueError, 'frozen_sources_changed_since_approval:scripts/cap8192.py'):
            self.run_campaign()
        with self.assertRaisesRegex(ValueError, 'campaign_approval_exists'):
            campaign.approve('owner', self.root)

    def test_a_live_lock_refuses_a_second_runner(self):
        campaign.approve('owner', self.root)
        spec = campaign.load_spec(self.root)
        (campaign.campaign_dir(spec, self.root) / 'campaign.lock').write_text('123')
        with self.assertRaisesRegex(ValueError, 'campaign_lock_exists'):
            self.run_campaign()


    def test_a_nonzero_exit_after_a_seal_stops_the_campaign(self):
        campaign.approve('owner', self.root)
        self.calls_per_session = 20
        self.exit_code = 3
        result = self.run_campaign()
        self.assertEqual((result['reason'], result['session'], result['exit_code']), ('session_needs_owner', 1, 3))
        self.assertFalse(script.session_dir(2, self.root).exists())

    def test_the_owner_can_acknowledge_a_closed_session_and_continue(self):
        campaign.approve('owner', self.root)
        self.backend = factory(fail_after=3)
        self.assertEqual(self.run_campaign()['reason'], 'session_needs_owner')
        with self.assertRaisesRegex(ValueError, 'nothing_to_acknowledge'):
            campaign.acknowledge(2, 'owner', self.root)
        record = campaign.acknowledge(1, 'owner', self.root)
        self.assertTrue(record['status'].startswith('failure'))
        self.backend = factory()
        result = self.run_campaign()
        self.assertEqual((result['reason'], result['session']), ('schedule_complete', 2))
        self.assertEqual(campaign.session_status(script, 1, self.root), record['status'])  # untouched

    def test_an_unexpected_error_is_recorded_and_stops(self):
        campaign.approve('owner', self.root)
        with patch.object(script, 'prepare', side_effect=OSError('disk full')):
            result = self.run_campaign()
        self.assertEqual(result['reason'], 'runner_error')
        self.assertIn('disk full', result['error'])
        self.assertEqual(self.log()[-1]['reason'], 'runner_error')
        spec = campaign.load_spec(self.root)
        self.assertFalse((campaign.campaign_dir(spec, self.root) / 'campaign.lock').exists())

    def test_a_plan_binding_unapproved_bytes_is_refused_before_launch(self):
        approval = campaign.approve('owner', self.root)
        script.prepare(1, self.root)
        plan_path = script.session_dir(1, self.root) / 'plan.json'
        plan = json.loads(plan_path.read_text())
        plan['source_sha256']['scripts/cap8192.py'] = '0' * 64
        plan_path.write_text(json.dumps(plan))
        result = self.run_campaign()
        self.assertEqual(result['reason'], 'runner_error')
        self.assertIn('plan_binds_unapproved_sources:scripts/cap8192.py', result['error'])
        self.assertIn('scripts/cap8192.py', approval['source_sha256'])
        self.assertFalse(script.started(script.session_dir(1, self.root)))


if __name__ == '__main__':
    unittest.main()
