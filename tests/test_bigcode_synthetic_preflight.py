"""Pure diagnostic contracts: no candidate or upstream code is executed here."""
import unittest
from bigcode_synthetic_preflight import diagnose, require_container


class BigCodeDiagnosticTests(unittest.TestCase):
    def test_raw_pass_does_not_imply_valid_measurement(self):
        self.assertEqual(diagnose("pass", {}, {}), "invalid_empty_suite")
        self.assertEqual(diagnose("pass", {}, {"tests_run": 2, "skipped": 2}), "invalid_all_skipped")
        self.assertEqual(diagnose("pass", {}, {"tests_run": 2, "skipped": 1}), "valid_pass")

    def test_timeout_inside_unittest_is_not_wrong_answer(self):
        self.assertEqual(diagnose("fail", {"test_x": "TimeoutException: Timed out!"}, {"errors": 1}), "timeout")
        self.assertEqual(diagnose("timeout", {}, {}), "timeout")

    def test_separate_failures_errors_and_imports(self):
        self.assertEqual(diagnose("fail", {}, {"failures": 1}), "assertion_failure")
        self.assertEqual(diagnose("fail", {"test_x": "ValueError"}, {"errors": 1}), "runtime_error")
        self.assertEqual(diagnose("fail", {"ALL": "No module named 'synthetic_missing'"}, {}), "import_error")
        self.assertEqual(diagnose("fail", {"ALL": "invalid syntax (__test__, line 1)"}, {}), "syntax_error")

    def test_host_execution_guard(self):
        from unittest.mock import patch
        with patch("bigcode_synthetic_preflight.platform.system", return_value="Windows"):
            with self.assertRaisesRegex(RuntimeError, "Linux Docker"):
                require_container()


if __name__ == "__main__":
    unittest.main()
