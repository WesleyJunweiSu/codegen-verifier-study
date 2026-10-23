"""Campaign progress report on a mirrored root: a real fake-backend campaign, then hand-made live states."""
from datetime import datetime, timedelta, timezone
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import campaign
import campaign_report as report_script
import cap8192 as script
from test_cap8192 import ROOT, factory, mirror_root, no_exit
from test_campaign import FakeRepo, probe_runner
from verifier_study.journal import save

NOW = datetime(2026, 10, 23, 3, 0, tzinfo=timezone.utc)


def stamp(seconds_ago):
    return (NOW - timedelta(seconds=seconds_ago)).isoformat()


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = mirror_root(self.tmp.name)
        os.symlink(ROOT / 'runs' / 'gpu-benchmark-20261022', self.root / 'runs' / 'gpu-benchmark-20261022')
        self.calls_per_session = 10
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
        if 'probe' in argv:
            script.probe(probe_runner(True), free_mib=lambda: 12000, root=root)
            return 0
        k = int(argv[argv.index('--session') + 1])
        script.generate(k, backend_factory=factory(), free_mib=lambda: 12000, require_committed=False, root=root,
                        exit=no_exit)
        return 0

    def run_campaign(self, **kw):
        campaign.approve('owner', self.root)
        return campaign.run(self.root, repo=FakeRepo(self.root), command=self.command, **kw)

    def report(self):
        return report_script.report(self.root, now=NOW)

    def test_before_the_first_session_the_estimate_is_an_upper_bound(self):
        r = self.report()
        self.assertEqual((r['probe'], r['sessions'], r['anomalies']), (None, [], []))
        est = r['estimate']
        self.assertEqual((est['thinking_calls_left'], est['pool_tokens_left']), (48, 48 * 4096))
        self.assertEqual((est['thinking_basis'], est['pool_basis']), ('cap_at_benchmark_rate_upper_bound', 'c1'))
        self.assertEqual(est['thinking_seconds_each'], 663)
        self.assertAlmostEqual(est['pool_tokens_per_second'], 20.0, places=1)
        self.assertIn('48 thinking calls', report_script.text(r))

    def test_a_finished_campaign_reports_every_task_done(self):
        self.calls_per_session = 100
        self.assertEqual(self.run_campaign()['reason'], 'schedule_complete')
        r = self.report()
        self.assertEqual([s['status'] for s in r['sessions']], ['time_budget_exhausted', 'schedule_complete'])
        self.assertEqual(r['tasks'], {'total': 48, 'thinking_done': 48, 'pool_done': 48, 'both_done': 48})
        self.assertEqual((r['estimate']['generation_hours_left'], r['anomalies'], r['probe']), (0, [], True))
        self.assertEqual(r['estimate']['thinking_basis'], 'campaign_mean')
        self.assertEqual(r['last_log']['reason'], 'schedule_complete')

    def test_a_live_session_and_what_gets_flagged(self):
        self.run_campaign(through_session=1)
        first = self.report()
        self.assertEqual(first['sessions'][0]['calls'], 10)
        self.assertEqual(first['anomalies'], ['stopped:through_session_reached'])
        spec = campaign.load_spec(self.root)
        with (campaign.campaign_dir(spec, self.root) / 'campaign-log.jsonl').open('a') as stream:
            stream.write(json.dumps({'step': 'start', 'time_utc': stamp(3700)}) + '\n')  # the owner reran it
        run = script.session_dir(2, self.root)
        run.mkdir()
        save(run / 'session-active.json', {'started_utc': stamp(3600)})
        save(run / 'heartbeat.json', {'time_utc': stamp(200), 'interval_seconds': 15})
        task = script.task_ids(self.root)[5]  # session 1 stopped before this task
        save(run / 'active-call.json', {'task_id': task, 'arm': 'reasoning', 'call_index': 0, 'seed': 1,
                                        'max_new_tokens': 8192, 'started_utc': stamp(1600)})
        rows = [{'task_id': task, 'arm': 'iid', 'call_index': 9, 'seed': 2, 'max_new_tokens': 4096,
                 'output_tokens': 4096, 'wall_seconds': 1500.0, 'soft_time_limit_reached': True},
                {'task_id': task, 'arm': 'iid', 'call_index': 10, 'seed': 3, 'max_new_tokens': 4096,
                 'output_tokens': 600, 'wall_seconds': 200.0, 'peak_vram_bytes': 13 * 2 ** 30}]
        (run / 'generations.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows) + '{"task_id": "Big')
        r = self.report()
        live = r['sessions'][1]
        self.assertEqual((live['status'], live['calls'], live['heartbeat_age_seconds']), ('running', 2, 200))
        self.assertEqual(live['active_call']['running_seconds'], 1600)
        label = 's2:%s:iid' % task
        self.assertEqual(r['anomalies'], ['call_past_its_wall:s2', 'heartbeat_stale:s2', 'wall_cut:' + label,
                                          'slow_call:' + label, 'over_vram_guard:' + label, 'slow_call:' + label])
        self.assertIn('running', report_script.text(r))
        # The worker dies: a failure record closes the session and the unrecorded call is charged at its cap.
        (run / 'session-active.json').unlink()
        save(run / 'failure.json', {'type': 'WorkerExitedWithoutRecord'})
        r = self.report()
        self.assertEqual(r['lost_calls'], 1)
        self.assertIn('lost_call:s2:%s:reasoning' % task, r['anomalies'])
        self.assertIn('failure:s2:WorkerExitedWithoutRecord', r['anomalies'])
        self.assertEqual(r['tasks']['thinking_done'], first['tasks']['thinking_done'] + 1)

    def test_a_stop_and_a_failed_push_are_flagged(self):
        self.run_campaign(through_session=1)
        spec = campaign.load_spec(self.root)
        log = campaign.campaign_dir(spec, self.root) / 'campaign-log.jsonl'
        with log.open('a') as stream:
            stream.write(json.dumps({'step': 'push_failed', 'time_utc': stamp(10)}) + '\n')
        r = self.report()
        self.assertIn('stopped:through_session_reached', r['anomalies'])
        self.assertIn('push_failed:' + stamp(10), r['anomalies'])


if __name__ == '__main__':
    unittest.main()
