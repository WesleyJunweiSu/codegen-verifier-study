"""Synthetic projection/audit fixtures only; never execute stored task code."""
import importlib.util
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

from bigcode_public import (
    METADATA_FIELDS, PUBLIC_FIELDS, BoundaryError, audit_public, enroll,
    normalize_libs, project_parquet,
)

HAS_ARROW = importlib.util.find_spec('pyarrow') is not None


def public_row(task_id='BigCodeBench/0'):
    return dict(task_id=task_id, libs=['numpy'], complete_prompt='def f():\n    """Example.\n    >>> f()\n    2\n    """\n',
                code_prompt='import numpy as np\nfrom os import path\ndef f():\n', entry_point='f')


class PurePublicBoundaryTest(unittest.TestCase):
    def test_libs_bounded_literal_parser(self):
        self.assertEqual(normalize_libs('["numpy", "os", "numpy"]'), ['numpy', 'os'])
        self.assertEqual(normalize_libs("['os', 'numpy']"), ['numpy', 'os'])
        for value in ["__import__('os').system('forbidden')", '[x for x in range(2)]',
                      {'numpy': True}, ['../secret'], [1], ('numpy',), 'x' * 16385, ['os'] * 129]:
            with self.subTest(kind=type(value).__name__), self.assertRaises(BoundaryError):
                normalize_libs(value)

    def test_order_independent_enrollment_and_no_library_filter(self):
        metadata = [dict(task_id='BigCodeBench/'+str(i), libs=['numpy'] if i % 2 else ['unsupported_library']) for i in range(8)]
        a = enroll(metadata, 'fixed-salt', dev_count=3, expected_count=8)
        b = enroll(list(reversed(metadata)), 'fixed-salt', dev_count=3, expected_count=8)
        self.assertEqual(a, b)
        self.assertEqual(len(a['development_ids']), 3)
        self.assertEqual(len(a['final_ids']), 5)
        self.assertFalse(set(a['development_ids']) & set(a['final_ids']))
        changed = [dict(task_id=r['task_id'], libs=['different_library']) for r in metadata]
        c = enroll(changed, 'fixed-salt', dev_count=3, expected_count=8)
        self.assertEqual(a['development_ids'], c['development_ids'])
        self.assertEqual(a['final_ids'], c['final_ids'])
        with self.assertRaises(BoundaryError):
            enroll(metadata[:-1]+metadata[:1], 'fixed-salt', 3, 8)
        for bad in ['BigCodeBench/01', 'BigCodeBench/1\n', 'wrong/1', 1, 'BigCodeBench/../1']:
            with self.subTest(bad_id=repr(bad)), self.assertRaises(BoundaryError):
                enroll([dict(task_id=bad, libs=[]), dict(task_id='BigCodeBench/2', libs=[])], 's', 1, 2)

    def test_static_audit_never_executes_source_or_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp)/'MUST_NOT_EXIST'
            row = public_row()
            side_effect = '__import__("pathlib").Path('+repr(str(marker))+').write_text("executed")'
            row['complete_prompt'] = side_effect+'\n\ndef f():\n    """Examples.\n    >>> '+side_effect+'\n    8\n    >>> x = 3\n    """\n'
            result = audit_public(row)
            self.assertFalse(marker.exists())
            self.assertEqual(result['parse_status'], 'ok')
            self.assertEqual(result['doctest_examples'], 2)
            self.assertEqual(result['want_bearing_examples'], 1)
            self.assertEqual(result['code_prompt_imports'], ['numpy', 'os'])
            self.assertEqual(result['code_prompt_imports_status'], 'recovered_with_pass')
            self.assertNotIn(side_effect, json.dumps(result))

    def test_audit_error_payload_is_not_exposed(self):
        row = public_row(); row['complete_prompt'] = 'SENSITIVE_SENTINEL = (\n'
        result = audit_public(row)
        self.assertEqual(result['parse_error_type'], 'SyntaxError')
        self.assertIsNone(result['doctest_examples'])
        self.assertNotIn('SENSITIVE_SENTINEL', json.dumps(result))
        row['canonical_solution'] = 'PROTECTED_SENTINEL'
        with self.assertRaises(BoundaryError) as caught:
            audit_public(row)
        self.assertNotIn('PROTECTED_SENTINEL', str(caught.exception))


class ArrowCallContractTest(unittest.TestCase):
    def test_white_list_before_conversion_and_filter_before_dev_conversion(self):
        calls = []; converted = []; filtered = []
        originals = [public_row('BigCodeBench/0'), public_row('BigCodeBench/1')]

        class Schema:
            def __init__(self, fields): self.names = list(fields)
            def get_field_index(self, name): return self.names.index(name)

        class Batch:
            def __init__(self, fields, data, filtered_flag=False):
                self.schema = Schema(fields); self.data = data; self.filtered_flag = filtered_flag
            def column(self, index): return [r[self.schema.names[index]] for r in self.data]
            def filter(self, mask):
                filtered.append(True)
                return Batch(self.schema.names, [r for r, keep in zip(self.data, mask) if keep], True)
            def to_pylist(self):
                if set(self.schema.names) == set(PUBLIC_FIELDS):
                    self.assert_filtered()
                converted.append([r['task_id'] for r in self.data])
                return [{f:r[f] for f in self.schema.names} for r in self.data]
            def assert_filtered(self):
                if not self.filtered_flag: raise AssertionError('public_to_python_before_filter')

        class Reader:
            def __init__(self, path): pass
            def iter_batches(self, *, columns, use_pandas_metadata, batch_size):
                calls.append((columns, use_pandas_metadata, batch_size))
                if tuple(columns) not in (METADATA_FIELDS, PUBLIC_FIELDS):
                    raise AssertionError('non_allowlisted_read')
                yield Batch(columns, originals)

        pa = types.ModuleType('pyarrow'); pa.__path__ = []
        pc = types.ModuleType('pyarrow.compute'); pq = types.ModuleType('pyarrow.parquet')
        pa.array = lambda values, type=None: list(values); pa.string = lambda: 'string'
        pc.is_in = lambda values, value_set: [v in value_set for v in values]
        pq.ParquetFile = Reader
        with patch.dict('sys.modules', {'pyarrow':pa, 'pyarrow.compute':pc, 'pyarrow.parquet':pq}):
            metadata = project_parquet('synthetic-never-read')
            public = project_parquet('synthetic-never-read', ['BigCodeBench/1'])
        self.assertEqual(calls, [(list(METADATA_FIELDS), False, 64), (list(PUBLIC_FIELDS), False, 64)])
        self.assertEqual(converted, [['BigCodeBench/0', 'BigCodeBench/1'], ['BigCodeBench/1']])
        self.assertEqual(filtered, [True])
        self.assertEqual(set(metadata[0]), set(METADATA_FIELDS))
        self.assertEqual([r['task_id'] for r in public], ['BigCodeBench/1'])


@unittest.skipUnless(HAS_ARROW, 'pyarrow unavailable; real synthetic Parquet test needs the GPU Python runtime')
class SyntheticParquetTest(unittest.TestCase):
    def test_protected_columns_never_in_projected_python_rows(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        rows = [public_row('BigCodeBench/'+str(i)) for i in range(3)]
        for row in rows:
            row.update(canonical_solution='PROTECTED_SOLUTION_SENTINEL', test='PROTECTED_TEST_SENTINEL',
                       score='PROTECTED_SCORE_SENTINEL', instruct_prompt='EXCLUDED_VARIANT_SENTINEL')
        rows[2]['complete_prompt'] = 'UNSELECTED_FINAL_PROMPT_SENTINEL'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'synthetic.parquet'
            pq.write_table(pa.Table.from_pylist(rows), path)
            metadata = project_parquet(path)
            public = project_parquet(path, ['BigCodeBench/0', 'BigCodeBench/1'])
            self.assertEqual(len(metadata), 3)
            self.assertEqual(len(public), 2)
            self.assertTrue(all(set(r) == set(METADATA_FIELDS) for r in metadata))
            self.assertTrue(all(set(r) == set(PUBLIC_FIELDS) for r in public))
            serialized = json.dumps([metadata, public])
            for sentinel in ['PROTECTED_SOLUTION_SENTINEL', 'PROTECTED_TEST_SENTINEL', 'PROTECTED_SCORE_SENTINEL',
                             'EXCLUDED_VARIANT_SENTINEL', 'UNSELECTED_FINAL_PROMPT_SENTINEL']:
                self.assertNotIn(sentinel, serialized)
            self.assertEqual(project_parquet(path, []), [])
            with self.assertRaises(BoundaryError):
                project_parquet(path, ['BigCodeBench/999'])


if __name__ == '__main__':
    unittest.main()
