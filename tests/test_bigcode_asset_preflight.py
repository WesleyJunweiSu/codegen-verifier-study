'''Pure source/guard/ID contracts; never execute any synthetic asset snippet.'''
import ast
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
SPEC = importlib.util.spec_from_file_location('asset_preflight', ROOT / 'scripts/bigcode_asset_preflight.py')
preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preflight)


class AssetPreflightContractTest(unittest.TestCase):
    def test_exact_six_ids_and_bounded_budget(self):
        self.assertEqual(list(preflight.CASES), ['stopwords_read', 'native_download_offline',
            'local_index_download', 'unknown_corpus_rejected', 'tesseract_version_languages', 'ocr_fixed_text'])
        self.assertEqual(preflight.CASE_SECONDS, 20)
        self.assertEqual(preflight.TOTAL_SECONDS, 120)

    def test_sources_parse_as_data_only_and_reject_unknown_id(self):
        with patch.object(preflight.subprocess, 'Popen', side_effect=AssertionError('no_execution')):
            for case_id in preflight.CASES:
                ast.parse(preflight.case_source(case_id))
            with self.assertRaises(ValueError):
                preflight.case_source('untrusted;code')

    def test_guard_precedes_asset_reads_or_child_execution(self):
        with patch.object(preflight.common.platform, 'system', return_value='Windows'), \
             patch.object(preflight.subprocess, 'Popen', side_effect=AssertionError('no_execution')):
            with self.assertRaises(RuntimeError):
                preflight.main(['--assets', 'MUST_NOT_READ.json', '--output', 'MUST_NOT_WRITE'])
            with self.assertRaises(RuntimeError):
                preflight.run_case('stopwords_read', Path('MUST_NOT_WRITE'), 0)

    def test_configuration_keeps_original_download_method(self):
        tree = ast.parse(preflight.LOCAL_CONFIG)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self.assertFalse(isinstance(target, ast.Attribute) and target.attr == 'download')
        self.assertIn("d.url = Downloader.DEFAULT_URL", preflight.LOCAL_CONFIG)
        self.assertIn("d.download_dir = '/opt/nltk_data'", preflight.LOCAL_CONFIG)
        self.assertIn('result is False and raised', preflight.CASES['unknown_corpus_rejected'])
        self.assertIn('result is False', preflight.CASES['native_download_offline'])
        self.assertIn('result is True', preflight.CASES['local_index_download'])

    def test_frozen_ocr_and_separate_native_timeout(self):
        self.assertIn('--oem 1 --psm 7 --dpi 300', preflight.CASES['ocr_fixed_text'])
        self.assertIn('(640, 160)', preflight.CASES['ocr_fixed_text'])
        self.assertIn('64)', preflight.CASES['ocr_fixed_text'])
        self.assertIn("normalized == 'TEST 123'", preflight.CASES['ocr_fixed_text'])
        self.assertEqual([name for name, src in preflight.CASES.items() if 'setdefaulttimeout' in src], ['native_download_offline'])

    def test_inherited_failure_classifier_does_not_treat_asset_error_as_pass(self):
        f = preflight.common.classify_result
        self.assertEqual(f('operation', 0, '', ''), 'pass')
        self.assertEqual(f('operation', 1, '', 'AssertionError'), 'assertion_failure')
        self.assertEqual(f('operation', 1, '', 'LookupError'), 'runtime_error')
        self.assertEqual(f('operation', 77, '', ''), 'runtime_error')
        self.assertEqual(f('operation', -9, '', '', timed_out=True), 'timeout')
        self.assertEqual(f('operation', 0, '', '', cleanup_ok=False), 'cleanup_error')


if __name__ == '__main__':
    unittest.main()
