"""The launcher records worker exit and never restarts it."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import launch_bounded


class LaunchBoundedTests(unittest.TestCase):
    def test_clean_exit_records_observation_without_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            code = launch_bounded.launch(run, [sys.executable, '-c', 'pass'])
            self.assertEqual(code, 0)
            observation = json.loads((run / 'launcher-observation.json').read_text())
            self.assertEqual(observation['exit_code'], 0)
            self.assertFalse((run / 'failure.json').exists())
            self.assertFalse((run / 'launcher-active.json').exists())

    def test_crash_without_record_writes_failure_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            code = launch_bounded.launch(run, [sys.executable, '-c', 'import sys; sys.exit(3)'])
            self.assertEqual(code, 3)
            failure = json.loads((run / 'failure.json').read_text())
            self.assertEqual((failure['type'], failure['exit_code']), ('WorkerExitedWithoutRecord', 3))
            self.assertTrue(json.loads((run / 'launcher-observation.json').read_text())['failure_record_written'])

    def test_existing_failure_record_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            run.mkdir()
            (run / 'failure.json').write_text('{"type": "literal"}')
            launch_bounded.launch(run, [sys.executable, '-c', 'import sys; sys.exit(2)'])
            self.assertEqual(json.loads((run / 'failure.json').read_text()), {'type': 'literal'})


if __name__ == '__main__':
    unittest.main()
