"""Development-only logical Parquet projection, invoked only after seal/release gates.

Arrow may transiently decode other rows from shared pages. Only authorized dev
rows are returned/materialized as Python records. No final-row inspection,
serialization, reference execution, or scoring; never claim zero physical decode.
"""
import hashlib
import importlib.metadata
import json
from pathlib import Path


def project(path, ids, expected_sha256, expected_bytes):
    if len(ids)!=len(set(ids)) or not ids:raise ValueError("invalid_development_ids")
    path=Path(path)
    if path.stat().st_size!=expected_bytes or hashlib.sha256(path.read_bytes()).hexdigest()!=expected_sha256:
        raise ValueError("source_identity_mismatch")
    if importlib.metadata.version("pyarrow")!="24.0.0":raise ValueError("projection_runtime_mismatch")
    try:
        import pyarrow.parquet as pq
        table=pq.read_table(path,columns=["task_id","code_prompt","canonical_solution","test"],
            filters=[("task_id","in",list(ids))],use_pandas_metadata=False)
        rows=table.to_pylist()
        if len(rows)!=len(ids) or {r["task_id"] for r in rows}!=set(ids):raise ValueError("projection_coverage")
        byid={r["task_id"]:{"task_id":r["task_id"],"code_prompt":r["code_prompt"],
            "canonical_solution":r["canonical_solution"],"test_code":r["test"]} for r in rows}
        if any(not isinstance(v,str) for r in byid.values() for v in r.values()):raise ValueError("projection_field_type")
        return [byid[t] for t in ids]
    except Exception as exc:
        # Reader exceptions can quote dataset content; expose only the class.
        raise ValueError("projection_failed_"+type(exc).__name__) from None
