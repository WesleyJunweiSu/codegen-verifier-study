'''Host-safe contracts: config/status/guard inspection only. Never run probe code.'''
import ast
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('library_preflight', ROOT / 'scripts/bigcode_library_preflight.py')
preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preflight)


class LibraryPreflightContractTest(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'configs/bigcode-library-probes.json').read_text(encoding='utf-8'))

    def test_fixed_complete_plan(self):
        plan = preflight.validate_config(self.config)
        self.assertEqual(len(plan), 36)
        self.assertEqual(len({row['probe_id'] for row in plan}), 36)
        self.assertEqual(sum(row['kind'] == 'import' for row in plan), 26)
        self.assertEqual(sum(row['kind'] == 'operation' for row in plan), 8)
        self.assertEqual(sum(row['kind'] == 'asset' for row in plan), 2)
        self.assertEqual(set(preflight.SNIPPETS), set(preflight.OPERATIONS + preflight.ASSETS))

    def test_reject_injected_missing_reordered_duplicate_or_unknown_config(self):
        cases = []
        for key in ['code', 'command', 'environment', 'cwd']:
            value = copy.deepcopy(self.config); value[key] = 'untrusted'; cases.append(value)
        for key in ['imports', 'operations', 'assets']:
            value = copy.deepcopy(self.config); value[key][0] = 'unknown'; cases.append(value)
            value = copy.deepcopy(self.config); value[key] = value[key][1:]; cases.append(value)
            value = copy.deepcopy(self.config); value[key].append(value[key][0]); cases.append(value)
            value = copy.deepcopy(self.config); value[key].reverse(); cases.append(value)
        value = copy.deepcopy(self.config); value['limits']['total_seconds'] = 181; cases.append(value)
        value = copy.deepcopy(self.config); value['schema_version'] = True; cases.append(value)
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError):
                preflight.validate_config(value)

    def test_source_resolver_is_allowlisted_text_only(self):
        with patch.object(preflight.subprocess, 'Popen', side_effect=AssertionError('must_not_execute')):
            for row in preflight.validate_config(self.config):
                source = preflight.probe_source(row['kind'], row['name'])
                self.assertIsInstance(source, str)
                ast.parse(source)  # Text inspection only; never compile/execute the snippet.
            for kind, name in [('import', 'os;bad'), ('operation', 'numpy'), ('asset', 'unknown'), ('other', 'numpy')]:
                with self.assertRaises(ValueError):
                    preflight.probe_source(kind, name)

    def test_pure_isolation_validation(self):
        good = dict(system='Linux', dockerenv=True, uid=65534, no_new_privileges='1',
                    cap_effective=0, isolated_run='1')
        self.assertEqual(preflight.validate_isolation(good), good)
        for key, bad in [('system', 'Windows'), ('dockerenv', False), ('uid', 0), ('uid', None),
                         ('uid', True), ('no_new_privileges', '0'), ('cap_effective', 1),
                         ('isolated_run', None), ('isolated_run', '0')]:
            value = dict(good); value[key] = bad
            with self.subTest(key=key, bad=bad), self.assertRaises(RuntimeError):
                preflight.validate_isolation(value)

    def test_host_guard_precedes_subprocess_or_config_access(self):
        with patch.object(preflight.platform, 'system', return_value='Windows'), \
             patch.object(preflight.subprocess, 'Popen', side_effect=AssertionError('must_not_execute')):
            with self.assertRaises(RuntimeError):
                preflight.main(['--probes', 'MUST_NOT_READ.json', '--output', 'MUST_NOT_WRITE'])
            with self.assertRaises(RuntimeError):
                preflight.run_probe({'kind': 'import', 'name': 'numpy'}, Path('MUST_NOT_WRITE'), 0)

    def test_failure_classification_and_asset_boundaries(self):
        classify = preflight.classify_result
        self.assertEqual(classify('import', 0, '', ''), 'pass')
        self.assertEqual(classify('import', 1, '', 'ModuleNotFoundError: x'), 'import_error')
        self.assertEqual(classify('operation', 1, '', 'ImportError: ABI mismatch'), 'import_error')
        self.assertEqual(classify('operation', 1, '', 'AssertionError'), 'assertion_failure')
        self.assertEqual(classify('operation', 1, '', 'RuntimeError'), 'runtime_error')
        self.assertEqual(classify('asset', 77, 'missing', ''), 'blocked_asset')
        self.assertEqual(classify('import', 77, 'missing', ''), 'runtime_error')
        self.assertEqual(classify('asset', 1, '', 'ImportError'), 'import_error')
        self.assertEqual(classify('operation', -9, '', '', timed_out=True), 'timeout')
        self.assertEqual(classify('operation', 0, '', '', cleanup_ok=False), 'cleanup_error')
        self.assertEqual(classify('operation', None, '', ''), 'driver_error')

    def test_budget_record_is_not_a_pass_and_has_zero_cost(self):
        record = preflight.empty_record({'kind': 'import', 'name': 'numpy', 'probe_id': 'import/numpy'}, 'not_run_budget')
        self.assertEqual(record['status'], 'not_run_budget')
        self.assertFalse(record['started'])
        self.assertIsNone(record['exit_code'])
        self.assertEqual(record['model_calls'], 0)
        self.assertEqual(record['wall_seconds'], 0.)


if __name__ == '__main__':
    unittest.main()
