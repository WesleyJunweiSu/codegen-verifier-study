"""Hash-bound development scoring payloads. No program execution or dataset loading."""
import json
import hashlib
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


def pack(enrollment,index,hidden_rows,public):
    if enrollment.get("scope")!="visible_selected_answers_only" or len(enrollment["batches"])!=4:
        raise ValueError("invalid_enrollment")
    ids=[t["task_id"] for b in enrollment["batches"] for t in b["tasks"]]
    if len(ids)!=48 or len(set(ids))!=48 or index not in range(4):raise ValueError("fixed48_required")
    batch=enrollment["batches"][index]
    if batch["batch_index"]!=index or len(batch["tasks"])!=12:raise ValueError("batch_mismatch")
    allowed=[t["task_id"] for t in batch["tasks"]]
    rows={r["task_id"]:r for r in hidden_rows}
    if len(rows)!=len(hidden_rows) or set(rows)!=set(allowed):raise ValueError("foreign_or_missing_hidden_row")
    for task in batch["tasks"]:
        r=rows[task["task_id"]];p=public[task["task_id"]]
        if set(r)!={"task_id","code_prompt","canonical_solution","test_code"}:raise ValueError("hidden_fields")
        if r["code_prompt"]!=p["code_prompt"] or task["entry_point"]!=p["entry_point"]:raise ValueError("public_scaffold_changed")
        if any(not isinstance(v,str) for v in r.values()):raise ValueError("nonstring_payload")
    return {"schema_version":1,"enrollment_sha256":digest(enrollment),"batch":batch,
            "hidden_rows":[rows[t] for t in allowed]}


def unpack(payload,expected_sha256,enrollment):
    if digest(payload)!=expected_sha256:raise ValueError("payload_hash_mismatch")
    if payload.get("schema_version")!=1 or payload["enrollment_sha256"]!=digest(enrollment):
        raise ValueError("enrollment_hash_mismatch")
    index=payload["batch"]["batch_index"]
    if index not in range(4) or payload["batch"]!=enrollment["batches"][index]:raise ValueError("selected_answer_changed")
    expected=[t["task_id"] for t in payload["batch"]["tasks"]]
    if [r["task_id"] for r in payload["hidden_rows"]]!=expected:raise ValueError("hidden_order_mismatch")
    return payload["batch"],payload["hidden_rows"]


def aggregate_artifacts(enrollment,paths):
    from verifier_study.bigcode_scoring import aggregate
    ids=[t["task_id"] for b in enrollment["batches"] for t in b["tasks"]]
    rows=[];seen=set()
    for index,path in paths:
        if index in seen or index not in range(4):raise ValueError("duplicate_batch")
        seen.add(index)
        actual=[json.loads(x) for x in Path(path).read_text().splitlines() if x]
        expected=[t["task_id"] for t in enrollment["batches"][index]["tasks"]]
        # Interrupted batches may contain an enrollment-order prefix only.
        if [r["task_id"] for r in actual]!=expected[:len(actual)]:raise ValueError("batch_result_order")
        rows.extend({"task_id":r["task_id"],"outcomes":r["outcomes"]} for r in actual)
    return aggregate(ids,rows)
