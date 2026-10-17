"""Mocked completion handoff tests: no credentials, network, Git or task execution."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import finish_trace_content as finish

TEMP_ROOT = Path(__file__).resolve().parent


class FinishTraceContentTests(unittest.TestCase):
    def test_private_verification_requires_exact_repository_and_true_flag(self):
        api = object.__new__(finish.GitHub)
        for metadata in [
            {'full_name': finish.REPO, 'private': False},
            {'full_name': 'another/private-repo', 'private': True},
            {'full_name': finish.REPO, 'private': 1},
        ]:
            with self.subTest(metadata=metadata), patch.object(api, 'call', return_value=metadata):
                with self.assertRaisesRegex(ValueError, 'repository_not_private'):
                    api.private()
        with patch.object(api, 'call', return_value={
            'full_name': finish.REPO, 'private': True, 'default_branch': 'main'
        }):
            self.assertTrue(api.private()['private'])

    def test_unrelated_staged_file_blocks_commit_and_push(self):
        calls = []
        def git(*args):
            calls.append(args)
            if args[0] == 'remote':
                return 'https://github.com/' + finish.REPO + '.git'
            if args == ('diff', '--cached', '--name-only'):
                return 'runs/bigcode-trace-content-20261017/result.json\nother-user-file.txt'
            return ''
        with patch.object(finish, 'git', side_effect=git):
            with self.assertRaisesRegex(ValueError, 'unrelated_staged_changes'):
                finish.commit_push(None, 'literal commit', ['runs/' + finish.RUN])
        self.assertFalse(any(c[0] in ('commit', 'push') for c in calls))

    def test_visibility_failure_blocks_any_push(self):
        calls = []
        class PublicAPI:
            def private(self):
                raise ValueError('repository_not_private')
        def git(*args):
            calls.append(args)
            if args[0] == 'remote':
                return 'https://github.com/' + finish.REPO + '.git'
            return ''
        with patch.object(finish, 'git', side_effect=git):
            with self.assertRaisesRegex(ValueError, 'repository_not_private'):
                finish.commit_push(PublicAPI(), 'literal commit', ['runs/' + finish.RUN])
        self.assertFalse(any(c[0] == 'push' for c in calls))

    def test_failed_generation_never_reaches_seal_audit(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as tmp:
            out = Path(tmp)
            (out/'failure.json').write_text('{}', encoding='utf-8')
            (out/'session-active.json').write_text('{}', encoding='utf-8')
            review = {'started_utc': datetime(2100, 1, 1, tzinfo=timezone.utc).isoformat()}
            with patch.object(finish, 'OUT', out), patch.object(finish, 'read', return_value=review), \
                 patch.object(finish, 'audit_seal') as audit:
                with self.assertRaisesRegex(ValueError, 'generation_failed_no_automatic_retry'):
                    finish.wait_generation()
                audit.assert_not_called()

    def test_active_action_blocks_dispatch_preflight(self):
        class API:
            def call(self, path):
                return {'workflow_runs': [{'id': 321}] if 'status=in_progress' in path else []}
        with self.assertRaisesRegex(ValueError, 'another_workflow_active:in_progress'):
            finish.verify_no_active_actions(API())

    def test_workflow_registration_poll_does_not_post(self):
        import urllib.error
        calls=[]
        class API:
            def call(self, path):
                calls.append(path)
                if len(calls)==1:
                    raise urllib.error.HTTPError('https://example.invalid',404,'pending',{},None)
                return {'workflow_runs': []}
        with patch.object(finish.time,'sleep'):
            self.assertEqual(finish.await_workflow_registered(API()),[])
        self.assertEqual(len(calls),2)
        self.assertTrue(all('/runs?' in p for p in calls))

    def run_handoff(self, root, uncertain_dispatch=False, generation_failure=False):
        out = root/'runs'/finish.RUN
        out.mkdir(parents=True)
        completion = out/'completion'
        log = []
        generation_commit, payload_commit, result_commit = 'a'*40, 'b'*40, 'c'*40
        run = {'id': 123, 'head_sha': payload_commit, 'status': 'completed',
               'conclusion': 'success', 'html_url': 'https://example.invalid/run/123',
               'created_at': 'literal', 'updated_at': 'literal', 'run_attempt': 1}
        analysis = {'aggregate': {'accuracy': {}, 'contrasts': {}}}
        class API:
            dispatches = 0
            workflow_queries = 0
            def private(self):
                log.append(('private',))
                return {'full_name': finish.REPO, 'private': True}
            def call(self, path, body=None):
                log.append(('api', path, body))
                if path.endswith('/dispatches'):
                    self.dispatches += 1
                    if uncertain_dispatch:
                        raise TimeoutError('uncertain accepted dispatch')
                    return {'status': 204}
                if '/actions/runs?per_page=1&status=' in path:
                    return {'workflow_runs': []}
                if '/actions/workflows/' in path:
                    self.workflow_queries += 1
                    return {'workflow_runs': [] if self.workflow_queries == 1 else [run]}
                if '/jobs?' in path:
                    return {'jobs': []}
                if '/artifacts?' in path:
                    return {'artifacts': [{'id': i + 100, 'name': 'trace-content-' + str(i),
                                          'expired': False} for i in range(4)]}
                raise AssertionError('unexpected API access: ' + path)
        api = API()
        def read(path):
            if Path(path).name == 'development-analysis.json':
                return analysis
            raise AssertionError('unexpected file read: ' + str(path))
        def commit(api, message, paths):
            log.append(('commit', message, paths))
            if message.startswith('Seal '): return generation_commit
            if message.startswith('Freeze '): return payload_commit
            return result_commit
        def wait():
            log.append(('wait_generation',))
            if generation_failure: raise ValueError('generation_not_sealed')
            return {'passed': True}
        def audit(**kwargs):
            log.append(('audit', kwargs))
            return {'passed': True}
        patches = [patch.object(finish, 'ROOT', root), patch.object(finish, 'OUT', out),
                    patch.object(finish, 'FIN', completion),
                   patch.object(finish, 'GitHub', return_value=api),
                   patch.object(finish, 'git', return_value='d'*40),
                   patch.object(finish, 'read', side_effect=read),
                   patch.object(finish, 'wait_generation', side_effect=wait),
                   patch.object(finish, 'audit_seal', side_effect=audit),
                   patch.object(finish, 'commit_push', side_effect=commit),
                   patch.object(finish, 'command', side_effect=lambda *args: log.append(('command', args))),
                   patch.object(finish, 'append_result_notes', side_effect=lambda _: log.append(('notes',))),
                   patch('trace_content_score.verify_release', return_value={}),
                   patch.object(sys, 'argv', ['finish_trace_content.py', '--start'])]
        for p in patches: p.start()
        try:
            if uncertain_dispatch or generation_failure:
                expected = TimeoutError if uncertain_dispatch else ValueError
                with self.assertRaises(expected): finish.main()
                with self.assertRaises(FileExistsError): finish.main()
            else:
                finish.main()
            return log, api, completion
        finally:
            for p in reversed(patches): p.stop()

    def test_seal_commit_precedes_export_and_exact_source_is_scored_once(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as tmp:
            log, api, completion = self.run_handoff(Path(tmp))
            self.assertEqual(api.dispatches, 1)
            audit_index = next(i for i, x in enumerate(log) if x[0] == 'audit')
            export_index = next(i for i, x in enumerate(log)
                                if x[0] == 'command' and x[1][0] == 'scripts/prepare_trace_content_scores.py')
            generation_commit_index = next(i for i, x in enumerate(log)
                                           if x[0] == 'commit' and x[1].startswith('Seal '))
            self.assertLess(generation_commit_index, audit_index)
            self.assertLess(audit_index, export_index)
            self.assertEqual(log[audit_index][1], {'require_committed': True})
            commands = [x[1] for x in log if x[0] == 'command']
            self.assertEqual(sum(c[0] == 'scripts/import_artifact.py' for c in commands), 4)
            for command in commands:
                if command[0] in ('scripts/import_artifact.py', 'scripts/analyze_trace_content.py'):
                    key = '--commit' if command[0] == 'scripts/import_artifact.py' else '--source-commit'
                    self.assertEqual(command[command.index(key) + 1], 'b'*40)
            self.assertEqual(set(c[0] for c in commands), {
                'scripts/prepare_trace_content_scores.py', 'scripts/trace_content_score.py',
                'scripts/github_ops.py', 'scripts/import_artifact.py', 'scripts/analyze_trace_content.py'})
            self.assertEqual([c for c in commands if c[0] == 'scripts/trace_content_score.py'][0][1], 'validate')
            self.assertTrue((completion/'dispatch-started.json').exists())
            self.assertFalse((completion/'failure.json').exists())

    def test_uncertain_dispatch_is_not_retried_and_second_handoff_is_refused(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as tmp:
            log, api, completion = self.run_handoff(Path(tmp), uncertain_dispatch=True)
            self.assertEqual(api.dispatches, 1)
            self.assertTrue((completion/'failure.json').exists())
            self.assertTrue((completion/'dispatch-started.json').exists())
            self.assertFalse(any(x[0] == 'command' and x[1][0] == 'scripts/analyze_trace_content.py' for x in log))

    def test_unsealed_generation_failure_never_exports_or_dispatches(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as tmp:
            log, api, completion = self.run_handoff(Path(tmp), generation_failure=True)
            self.assertEqual(api.dispatches, 0)
            self.assertFalse(any(x[0] == 'command' for x in log))
            self.assertTrue((completion/'failure.json').exists())

    def test_other_or_multiple_push_destinations_are_refused_before_staging(self):
        for destinations in ['https://github.com/another/repo.git',
                             'https://github.com/' + finish.REPO + '.git\nhttps://github.com/another/repo.git']:
            with self.subTest(destinations=destinations), patch.object(finish, 'git', return_value=destinations) as git:
                with self.assertRaisesRegex(ValueError, 'origin_repository_identity_changed'):
                    finish.commit_push(None, 'literal commit', ['runs/' + finish.RUN])
                self.assertEqual(git.call_count, 1)


if __name__ == '__main__':
    unittest.main()
