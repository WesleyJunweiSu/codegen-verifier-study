"""Column-restricted public projection and static audits; no task execution."""
import ast
import doctest
import hashlib
import json
import re

METADATA_FIELDS = ('task_id', 'libs')
PUBLIC_FIELDS = ('task_id', 'libs', 'complete_prompt', 'code_prompt', 'entry_point')
MAX_PROMPT_CHARS = 131072
MAX_LIBS_TEXT = 16384
MAX_LIBS = 128
_TASK_ID = re.compile(r'BigCodeBench/(?:0|[1-9][0-9]{0,8})\Z')
_LIBRARY = re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,127}\Z')


class BoundaryError(ValueError):
    """Contains a fixed diagnostic code only, never a source value."""


def _task_id(value):
    if not isinstance(value, str) or not _TASK_ID.fullmatch(value):
        raise BoundaryError('invalid_task_id')
    return value


def normalize_libs(value):
    """Parse only bounded lists of library names; never evaluate expressions."""
    if isinstance(value, str):
        if len(value) > MAX_LIBS_TEXT:
            raise BoundaryError('libs_text_limit')
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, RecursionError):
            try:
                value = ast.literal_eval(value)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                raise BoundaryError('invalid_libs_encoding') from None
    if not isinstance(value, list) or len(value) > MAX_LIBS:
        raise BoundaryError('invalid_libs_list')
    if any(not isinstance(v, str) or not _LIBRARY.fullmatch(v) for v in value):
        raise BoundaryError('invalid_library_name')
    return sorted(set(value))


def _validate_row(row, fields):
    if not isinstance(row, dict) or set(row) != set(fields):
        raise BoundaryError('unexpected_projection_fields')
    result = {'task_id': _task_id(row['task_id']), 'libs': normalize_libs(row['libs'])}
    if fields == PUBLIC_FIELDS:
        for field in ('complete_prompt', 'code_prompt'):
            value = row[field]
            if not isinstance(value, str) or not value or len(value) > MAX_PROMPT_CHARS:
                raise BoundaryError('invalid_public_prompt')
            result[field] = value
        entry = row['entry_point']
        if not isinstance(entry, str) or len(entry) > 128 or not entry.isidentifier():
            raise BoundaryError('invalid_entry_point')
        result['entry_point'] = entry
    return result


def project_parquet(path, development_ids=None):
    """Decode only selected columns; filter dev rows in Arrow before to_pylist.

    The caller verifies the opaque source byte size/hash before calling. Footer
    metadata is needed by Parquet; no protected-column values, statistics or
    schema metadata are serialized, displayed or converted to Python rows.
    """
    if development_ids is not None:
        if not isinstance(development_ids, (list, tuple, set, frozenset)):
            raise BoundaryError('invalid_development_ids')
        ids = [_task_id(t) for t in development_ids]
        if len(ids) != len(set(ids)):
            raise BoundaryError('duplicate_development_ids')
        ids = sorted(ids)
        fields = PUBLIC_FIELDS
    else:
        ids = None
        fields = METADATA_FIELDS
    try:
        import pyarrow as pa
        import pyarrow.compute as pc
        import pyarrow.parquet as pq
        source = pq.ParquetFile(path)
        result = []
        for batch in source.iter_batches(
                columns=list(fields), use_pandas_metadata=False, batch_size=64):
            names = batch.schema.names
            if len(names) != len(fields) or set(names) != set(fields):
                raise BoundaryError('unexpected_arrow_fields')
            if ids is not None:
                task_column = batch.column(batch.schema.get_field_index('task_id'))
                mask = pc.is_in(task_column, value_set=pa.array(ids, type=pa.string()))
                batch = batch.filter(mask)
            # Do not move conversion ahead of column restriction or row filter.
            result.extend(_validate_row(r, fields) for r in batch.to_pylist())
        observed = [r['task_id'] for r in result]
        if len(observed) != len(set(observed)):
            raise BoundaryError('duplicate_projected_task_ids')
        if ids is not None and set(observed) != set(ids):
            raise BoundaryError('development_id_coverage_mismatch')
        return sorted(result, key=lambda r: r['task_id'])
    except BoundaryError:
        raise
    except Exception as error:
        # PyArrow parse errors may quote source content. Never surface payloads.
        raise BoundaryError('parquet_projection_' + type(error).__name__) from None


def enroll(metadata, salt, dev_count=48, expected_count=148):
    """Rank all metadata IDs using a prespecified salt; never filter by libs."""
    if not isinstance(salt, str) or not salt or len(salt) > 256 or any(c in salt for c in '\r\n\0'):
        raise BoundaryError('invalid_enrollment_salt')
    if type(dev_count) is not int or type(expected_count) is not int or not 0 < dev_count < expected_count:
        raise BoundaryError('invalid_enrollment_counts')
    if not isinstance(metadata, list) or len(metadata) != expected_count:
        raise BoundaryError('metadata_count_mismatch')
    canonical = sorted((_validate_row(r, METADATA_FIELDS) for r in metadata), key=lambda r: r['task_id'])
    ids = [r['task_id'] for r in canonical]
    if len(ids) != len(set(ids)):
        raise BoundaryError('duplicate_enrollment_task_ids')
    ranking = sorted(ids, key=lambda t: (hashlib.sha256((salt+'\n'+t).encode('utf-8')).hexdigest(), t))
    return {'salt': salt, 'development_ids': ranking[:dev_count],
            'final_ids': ranking[dev_count:], 'metadata': canonical}


def _parse(text):
    try:
        return ast.parse(text), None
    except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError) as error:
        return None, type(error).__name__


def audit_public(row):
    """Inspect syntax/docstrings/imports without running examples or code."""
    row = _validate_row(row, PUBLIC_FIELDS)
    complete = row['complete_prompt']
    tree, error_type = _parse(complete)
    result = {
        'task_id': row['task_id'],
        'parse_status': 'ok' if tree is not None else 'parse_error',
        'parse_error_type': error_type,
        'doctest_examples': None,
        'want_bearing_examples': None,
        'doctest_status': 'not_parsed',
        'doctest_error_type': None,
        'characters': {f: len(row[f]) for f in ('complete_prompt', 'code_prompt', 'entry_point')},
        'complete_prompt_sha256': hashlib.sha256(complete.encode('utf-8')).hexdigest(),
        'code_prompt_sha256': hashlib.sha256(row['code_prompt'].encode('utf-8')).hexdigest(),
    }
    if tree is not None:
        examples = []
        try:
            parser = doctest.DocTestParser()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    doc = ast.get_docstring(node, clean=False)
                    if doc is not None:
                        examples.extend(parser.get_examples(doc))
            result.update(doctest_status='ok', doctest_examples=len(examples),
                          want_bearing_examples=sum(bool(e.want.strip()) for e in examples))
        except (ValueError, SyntaxError, MemoryError, RecursionError) as error:
            result.update(doctest_status='parse_error', doctest_error_type=type(error).__name__)
    import_tree, import_error = _parse(row['code_prompt'])
    import_status = 'ok' if import_tree is not None else 'parse_error'
    if import_tree is None:
        # A scaffold commonly ends after a function header. A static pass body
        # permits import inspection without running or modifying the artifact.
        recovered, _ = _parse(row['code_prompt'] + '\n    pass\n')
        if recovered is not None:
            import_tree = recovered
            import_status = 'recovered_with_pass'
    modules = set()
    if import_tree is not None:
        for node in ast.walk(import_tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add('.' * node.level + (node.module or ''))
    result.update(code_prompt_imports=sorted(modules), code_prompt_imports_status=import_status,
                  code_prompt_parse_error_type=import_error)
    return result
