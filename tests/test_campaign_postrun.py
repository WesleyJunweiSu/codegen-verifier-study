"""Post-run rehearsal: what the campaign runner leaves behind is exactly what the scoring export accepts.

Runs whole fake-backend campaigns on a mirrored root (no model, no Docker), then the cloud export that
cap8192-score.yml runs after the progress branch is merged.
"""
import json
import tempfile
import unittest
from unittest.mock import patch

import campaign
import cap8192 as script
import cap8192_score as scoring
from test_cap8192 import factory, mirror_root, no_exit
from test_campaign import FakeRepo, probe_runner


class PostRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = mirror_root(self.tmp.name)
        self.calls_per_session = 100
        self.backend = factory()
        self.patches = [patch.object(script, 'runtime_matches', lambda plan: None),
                        patch.object(script, 'git', lambda root, *args: 'mirror'),
                        patch.object(script, 'preflight', lambda k, root=None, free_mib=None: {'ready': True}),
                        patch('verifier_study.bounded_session.BoundedSession.remaining',
                              lambda session: 10 ** 6 if len(session.records) < self.calls_per_session else 0)]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def command(self, argv, root):
        """Stands in for the probe and for generate under launch_bounded (a crash leaves a failure record)."""
        if 'probe' in argv:
            script.probe(probe_runner(True), free_mib=lambda: 12000, root=root)
            return 0
        k = int(argv[argv.index('--session') + 1])
        try:
            script.generate(k, backend_factory=self.backend, free_mib=lambda: 12000, require_committed=False,
                            root=root, exit=no_exit)
            return 0
        except Exception as exc:  # launch_bounded keeps a record the worker wrote itself
            if not (script.session_dir(k, root) / 'failure.json').exists():
                script.save(script.session_dir(k, root) / 'failure.json', {'type': 'WorkerExitedWithoutRecord',
                                                                           'error': str(exc)})
            return 1

    def run_campaign(self):
        return campaign.run(self.root, repo=FakeRepo(self.root), command=self.command)

    def export(self):
        pack = scoring.export(self.root)
        enroll = json.loads((self.root / scoring.BASE / 'score-inputs' / 'enrollment.json').read_text())
        return pack, enroll

    def test_a_clean_chain_exports_every_session(self):
        campaign.approve('owner', self.root)
        self.assertEqual(self.run_campaign()['reason'], 'schedule_complete')
        pack, enroll = self.export()
        self.assertEqual(len(pack['payload_sha256']), 8)
        self.assertEqual([(s['session'], s['closed_by'], s['lost_call']) for s in enroll['sessions']],
                         [(1, 'decision-freeze.json', None), (2, 'decision-freeze.json', None)])
        decisions = json.loads((self.root / scoring.BASE / 'final-decisions.json').read_text())
        self.assertEqual(len(decisions), 4 * 48)  # the thinking answer and three pool selectors per task
        self.assertEqual(len({d['task_id'] for d in decisions}), 48)

    def test_a_crash_the_owner_acknowledged_exports_with_the_lost_call_charged(self):
        campaign.approve('owner', self.root)
        self.backend = factory(fail_after=3)
        self.assertEqual(self.run_campaign()['reason'], 'session_needs_owner')
        campaign.acknowledge(1, 'owner', self.root)
        self.backend = factory()
        self.assertEqual(self.run_campaign()['reason'], 'schedule_complete')
        pack, enroll = self.export()
        self.assertEqual(len(pack['payload_sha256']), 8)
        first = enroll['sessions'][0]
        self.assertEqual((first['session'], first['closed_by'], first['rows']), (1, 'failure.json', 3))
        self.assertIsNotNone(first['lost_call'])
        with self.assertRaisesRegex(ValueError, 'export_exists'):
            scoring.export(self.root)

    def test_a_power_loss_closed_by_a_reviewed_recovery_exports(self):
        campaign.approve('owner', self.root)
        self.backend = factory(fail_after=5)
        self.assertEqual(self.run_campaign()['reason'], 'session_needs_owner')
        s1 = script.session_dir(1, self.root)
        (s1 / 'failure.json').unlink()  # what a power loss leaves: journals, no closing record
        self.assertEqual(campaign.session_status(script, 1, self.root), 'open_without_closing_record')
        script.propose_recovery(1, root=self.root)
        review_path = s1 / 'recovery-01' / 'recovery-review.json'
        review = json.loads(review_path.read_text())
        review.update(status='reviewed_interrupted_partial_seal', reviewer='owner', user_authorization='test')
        review_path.write_text(json.dumps(review))
        self.assertEqual(campaign.session_status(script, 1, self.root), 'interrupted_reviewed')
        campaign.acknowledge(1, 'owner', self.root)
        self.backend = factory()
        self.assertEqual(self.run_campaign()['reason'], 'schedule_complete')
        pack, enroll = self.export()
        self.assertEqual(len(pack['payload_sha256']), 8)
        first = enroll['sessions'][0]
        self.assertEqual((first['closed_by'], first['rows']), ('recovery-01/recovery-review.json', 5))
        self.assertIsNotNone(first['lost_call'])

    def test_export_refuses_while_the_last_session_is_open(self):
        campaign.approve('owner', self.root)
        self.calls_per_session = 10
        result = campaign.run(self.root, repo=FakeRepo(self.root), command=self.command, through_session=1)
        self.assertEqual(result['reason'], 'through_session_reached')
        script.prepare(2, root=self.root)
        script.save(script.session_dir(2, self.root) / 'session-active.json', {'pid': 1})  # a live worker
        with self.assertRaisesRegex(ValueError, 'earlier_session_not_closed:s2'):
            scoring.export(self.root)
        self.assertFalse((self.root / scoring.BASE / 'score-inputs').exists())

if __name__ == '__main__':
    unittest.main()
