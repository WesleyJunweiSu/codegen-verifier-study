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
from verifier_study.cap8192 import next_call
from verifier_study.journal import save

NOW = datetime(2026, 10, 23, 3, 0, tzinfo=timezone.utc)


def stamp(seconds_ago):
    return (NOW - timedelta(seconds=seconds_ago)).isoformat()


def touch(path, seconds_ago, value=None):
    """Write a file the report must only stat, dated `seconds_ago` before NOW."""
    if isinstance(value, bytes):
        path.write_bytes(value)
    else:
        save(path, value if value is not None else {'written': 'by the session'})
    os.utime(path, (NOW.timestamp() - seconds_ago,) * 2)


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
        self.assertEqual((est['thinking_basis'], est['pool_basis']),
                         ('every_call_to_the_cap_at_benchmark_rate', 'c1'))
        self.assertEqual(r['runner'], 'not_started')
        self.assertEqual(est['thinking_seconds_each'], 663)
        self.assertAlmostEqual(est['pool_tokens_per_second'], 20.0, places=1)
        self.assertIn('48 thinking calls', report_script.text(r))

    def test_a_finished_campaign_reports_every_task_done(self):
        self.calls_per_session = 100
        self.assertEqual(self.run_campaign()['reason'], 'schedule_complete')
        r = self.report()
        self.assertEqual([s['status'] for s in r['sessions']], ['time_budget_exhausted', 'schedule_complete'])
        self.assertEqual(r['tasks'], {'total': 48, 'thinking_done': 48, 'thinking_lost': 0, 'pool_done': 48,
                                      'both_done': 48})
        self.assertEqual((r['estimate']['generation_hours_left'], r['anomalies'], r['probe']), (0, [], True))
        self.assertEqual((r['runner'], r['approved_sessions']), ('stopped:schedule_complete', 5))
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
        ids, earlier = script.task_ids(self.root), script.c1_rows(self.root) + report_script.live_rows(
            script.session_dir(1, self.root) / 'generations.jsonl')
        run = script.session_dir(2, self.root)
        run.mkdir()
        rows = []
        for tokens, wall, extra in ((4096, 1500.0, {'soft_time_limit_reached': True}),
                                    (600, 200.0, {'peak_vram_bytes': 13 * 2 ** 30})):
            call = next_call(script.CFG, ids, earlier, rows)
            rows.append(dict(call, output_tokens=min(tokens, call['max_new_tokens']), wall_seconds=wall, **extra))
        labels = ['s2:%s:%s' % (r['task_id'], r['arm']) for r in rows]
        scheduled = next_call(script.CFG, ids, earlier, rows)
        (run / 'generations.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows) + '{"task_id": "Big')
        touch(run / 'session-active.json', 3600)
        touch(run / 'heartbeat.json', 20)
        touch(run / 'active-call.json', 1600, b'{"half written')  # stat only: its bytes are never read
        r = self.report()
        live = r['sessions'][1]
        self.assertEqual((live['status'], live['calls'], live['heartbeat_age_seconds']), ('running', 2, 20))
        self.assertEqual(live['active_call'], dict({k: scheduled[k] for k in ('task_id', 'arm', 'call_index',
                                                                             'max_new_tokens')},
                                                   running_seconds=1600))
        self.assertEqual(r['anomalies'], ['call_past_its_wall:s2', 'wall_cut:' + labels[0], 'slow_call:' + labels[0],
                                          'over_vram_guard:' + labels[1], 'slow_call:' + labels[1]])
        self.assertTrue(report_script.text(r).startswith('campaign bigcode-cap8192-20261022  runner '
                                                         'started_no_stop_logged'))
        self.assertIn('session 2: running', report_script.text(r))
        # Silence: the heartbeat stops, so the session no longer reads as running.
        os.utime(run / 'heartbeat.json', (NOW.timestamp() - 200,) * 2)
        silent = self.report()
        self.assertEqual(silent['sessions'][1]['status'], 'open_without_closing_record')
        self.assertIn('heartbeat_stale:s2', silent['anomalies'])
        # The worker died: a failure record closes the session; the unrecorded call is charged at its cap.
        (run / 'session-active.json').unlink()
        save(run / 'active-call.json', dict(scheduled, started_utc=stamp(1600)))
        save(run / 'failure.json', {'type': 'WorkerExitedWithoutRecord'})
        r = self.report()
        self.assertEqual(r['lost_calls'], 1)
        self.assertIn('lost_call:s2:%s:%s' % (scheduled['task_id'], scheduled['arm']), r['anomalies'])
        self.assertIn('failure:s2:WorkerExitedWithoutRecord', r['anomalies'])
        self.assertNotIn('heartbeat_stale:s2', r['anomalies'])
        before, after = silent['estimate'], r['estimate']
        if scheduled['arm'] == 'reasoning':
            self.assertEqual((r['tasks']['thinking_lost'], after['thinking_calls_left']),
                             (1, before['thinking_calls_left'] - 1))
        else:
            self.assertEqual(after['pool_tokens_left'], before['pool_tokens_left'] - scheduled['max_new_tokens'])

    def test_a_lost_thinking_call_is_charged_and_never_counted_as_done(self):
        self.run_campaign(through_session=1)
        ids = script.task_ids(self.root)
        earlier = script.c1_rows(self.root) + report_script.live_rows(
            script.session_dir(1, self.root) / 'generations.jsonl')
        run = script.session_dir(2, self.root)
        run.mkdir()
        call = next_call(script.CFG, ids, earlier, [])
        rows = [dict(call, output_tokens=call['max_new_tokens'], wall_seconds=100.0)]
        (run / 'generations.jsonl').write_text(json.dumps(rows[0]) + '\n')
        scheduled = next_call(script.CFG, ids, earlier, rows)
        self.assertEqual(scheduled['arm'], 'reasoning')
        save(run / 'active-call.json', dict(scheduled, started_utc=stamp(60)))
        save(run / 'failure.json', {'type': 'WorkerExitedWithoutRecord'})
        r = self.report()
        done = len({x['task_id'] for x in earlier if x['arm'] == 'reasoning'})
        self.assertEqual((r['tasks']['thinking_done'], r['tasks']['thinking_lost']), (done, 1))
        self.assertEqual(r['estimate']['thinking_calls_left'], 48 - done - 1)

    def test_an_unstarted_session_is_read_from_file_names_only(self):
        self.run_campaign(through_session=1)
        run = script.session_dir(2, self.root)
        script.prepare(2, root=self.root)
        self.assertEqual(self.report()['sessions'][1]['status'], 'prepared')
        (run / 'progress.json').write_bytes(b'{"status": "deferred_insuff')  # mid-replace: never parsed
        self.assertEqual(self.report()['sessions'][1]['status'], 'deferred_insufficient_vram')

    def test_a_lock_left_by_a_dead_runner_is_flagged(self):
        self.run_campaign(through_session=1)
        spec = campaign.load_spec(self.root)
        out = campaign.campaign_dir(spec, self.root)
        with (out / 'campaign-log.jsonl').open('a') as stream:
            stream.write(json.dumps({'step': 'start', 'time_utc': stamp(60), 'pid': 2 ** 22 + 12345}) + '\n')
        (out / 'campaign.lock').write_text('1')
        r = self.report()
        self.assertEqual(r['runner'], 'lock_without_live_runner')
        self.assertIn('lock_without_live_runner', r['anomalies'])
        with (out / 'campaign-log.jsonl').open('a') as stream:
            stream.write(json.dumps({'step': 'preflight', 'time_utc': stamp(30), 'pid': os.getpid()}) + '\n')
        self.assertEqual(self.report()['runner'], 'running')

    def test_a_stop_and_a_failed_push_are_flagged(self):
        self.run_campaign(through_session=1)
        spec = campaign.load_spec(self.root)
        log = campaign.campaign_dir(spec, self.root) / 'campaign-log.jsonl'
        with log.open('a') as stream:
            stream.write(json.dumps({'step': 'push_failed', 'time_utc': stamp(10)}) + '\n')
            stream.write(json.dumps({'step': 'commit_failed', 'time_utc': stamp(5)}) + '\n')
        r = self.report()
        self.assertIn('stopped:through_session_reached', r['anomalies'])
        self.assertIn('push_failed:' + stamp(10), r['anomalies'])
        self.assertIn('commit_failed:' + stamp(5), r['anomalies'])


if __name__ == '__main__':
    unittest.main()
