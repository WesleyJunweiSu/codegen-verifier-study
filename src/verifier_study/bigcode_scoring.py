"""Visible-only seal verification, fixed batch enrollment and missingness analysis.

No model, dataset loader or program execution. Hidden transport is deliberately
outside this module and must follow committed generation and scorer freezes.
"""
import hashlib
import json
import math
from pathlib import Path
import random
from .bigcode_budget import arm_order, digest, extract_and_gate, next_call, selections, validate_rows


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line] if Path(path).exists() else []


def verify_records(plan, inputs, rows, decisions, seal, sessions):
    cfg=plan["config"]; ids=plan["task_ids"]
    if len(ids)!=len(set(ids)) or len(ids)!=cfg["task_count"]:
        raise ValueError("invalid_enrollment")
    expected_keys={(t,a) for t in ids for a in cfg["arms"]}
    bykey={(i["task_id"],i["arm"]):i for i in inputs}
    if set(bykey)!=expected_keys or len(inputs)!=len(expected_keys):
        raise ValueError("input_keys_mismatch")
    for i in inputs:
        if digest(i["input_ids"])!=i["input_ids_sha256"]: raise ValueError("input_digest")
    validate_rows(cfg,ids,rows)
    for row in rows:
        inp=bykey[(row["task_id"],row["arm"])]
        if not math.isfinite(row["wall_seconds"]) or row["model"]!=cfg["model"]:
            raise ValueError("generation_metadata")
        if row["input_ids_sha256"]!=inp["input_ids_sha256"] or row["input_tokens"]!=len(inp["input_ids"]):
            raise ValueError("input_binding")
        actual=extract_and_gate(row["raw_output"],row["arm"],inp["prelude"],inp["entry_point"])
        if actual!=row["selection"]: raise ValueError("selection_not_reproducible")
    if decisions!=selections(cfg,ids,rows): raise ValueError("selected_decisions_mismatch")
    if seal["status"] not in ("complete","time_budget_exhausted") or seal["hidden_labels_read"] is not False:
        raise ValueError("invalid_seal_state")
    remains=next_call(cfg,ids,rows) is not None
    if seal["remaining_calls_exist"]!=remains or (seal["status"]=="complete" and remains):
        raise ValueError("inconsistent_completion")
    if seal["model_calls"]!=len(rows) or seal["output_tokens"]!=sum(r["output_tokens"] for r in rows):
        raise ValueError("seal_cost_mismatch")
    if not sessions or sessions[-1]["status"]!=seal["status"]:
        raise ValueError("session_not_closed")
    for index,s in enumerate(sessions):
        if s["session_id"]!=index or s["status"] not in ("complete","time_budget_exhausted") or not math.isfinite(s["wall_seconds"]) or s["wall_seconds"]<0:
            raise ValueError("invalid_session")
    spent=sum(s["wall_seconds"] for s in sessions)
    if spent>cfg["limits"]["cumulative_session_seconds"]:
        raise ValueError("session_budget_exceeded")
    if seal["status"]=="time_budget_exhausted" and spent<cfg["limits"]["cumulative_session_seconds"]-2:
        raise ValueError("premature_time_budget_seal")
    if any(r["session_id"] not in range(len(sessions)) for r in rows): raise ValueError("missing_session")
    return bykey


def verify_generation(root, run):
    root,run=Path(root),Path(run)
    # Fail before reading inputs or any prospective hidden transport source.
    if not (run/"decision-freeze.json").is_file(): raise ValueError("generation_not_sealed")
    for name in ("active-call.json","session-active.json","failure.json","execution.lock"):
        if (run/name).exists(): raise ValueError("recovery_required:"+name)
    seal=read(run/"decision-freeze.json")
    for file,key in (("plan.json","plan_sha256"),("selected-decisions.json","decisions_sha256")):
        if sha(run/file)!=seal[key]: raise ValueError("seal_hash_mismatch:"+file)
    generation_hash=sha(run/"generations.jsonl") if (run/"generations.jsonl").exists() else None
    if generation_hash!=seal["generation_sha256"]: raise ValueError("generation_hash_mismatch")
    plan=read(run/"plan.json");cfg=plan["config"]
    for name,h in plan["source_sha256"].items():
        if sha(root/name)!=h: raise ValueError("source_changed:"+name)
    if sha(run/"inputs.json")!=plan["inputs_sha256"]: raise ValueError("inputs_changed")
    if sha(root/cfg["enrollment"])!=cfg["enrollment_sha256"]: raise ValueError("enrollment_changed")
    enrollment=read(root/cfg["enrollment"])
    if plan["task_ids"]!=enrollment["development_ids"] or set(plan["task_ids"]) & set(enrollment["final_ids"]):
        raise ValueError("protected_or_reordered_task")
    inputs=read(run/"inputs.json"); rows=read_rows(run/"generations.jsonl")
    decisions=read(run/"selected-decisions.json");sessions=read_rows(run/"sessions.jsonl")
    bykey=verify_records(plan,inputs,rows,decisions,seal,sessions)
    files=["decision-freeze.json","plan.json","inputs.json","selected-decisions.json","sessions.jsonl"]
    if generation_hash is not None:files.append("generations.jsonl")
    return {"plan":plan,"decisions":decisions,"inputs":bykey,
        "bindings":{(run/name).relative_to(root).as_posix():sha(run/name) for name in files}}


def batches(verified):
    cfg=verified["plan"]["config"];ids=verified["plan"]["task_ids"]
    if len(ids)!=48 or cfg["scoring"]["batches"]!=4 or cfg["scoring"]["tasks_per_batch"]!=12:
        raise ValueError("fixed48_four_batches_required")
    bykey={(d["task_id"],d["arm"]):d for d in verified["decisions"]}
    out=[]
    for index in range(4):
        tasks=[]
        for tid in ids[index*12:(index+1)*12]:
            arms=arm_order(cfg,tid)
            tasks.append({"task_id":tid,"entry_point":verified["inputs"][(tid,arms[0])]["entry_point"],
                "arm_order":arms,"decisions":[bykey[(tid,a)] for a in arms]})
        out.append({"batch_index":index,"tasks":tasks,"driver_seconds":2400,"max_program_runs":36,"max_attempts":1})
    return out


def aggregate(task_ids, rows, replicates=10000, seed=20261010):
    if len(task_ids)!=48 or len(set(task_ids))!=48: raise ValueError("full48_required")
    byid={}
    for row in rows:
        tid=row["task_id"]
        if tid not in task_ids or tid in byid: raise ValueError("duplicate_or_foreign_score")
        if set(row["outcomes"])!={"reasoning","iid"}: raise ValueError("invalid_arms")
        if any(x not in ("success","failure","unknown") for x in row["outcomes"].values()): raise ValueError("invalid_outcome")
        byid[tid]=row["outcomes"]
    allrows=[byid.get(t,{"reasoning":"unknown","iid":"unknown"}) for t in task_ids]
    intervals={"success":(1,1),"failure":(0,0),"unknown":(0,1)}
    lower=[];upper=[];accuracy={}
    for arm in ("reasoning","iid"):
        successes=sum(r[arm]=="success" for r in allrows);unknown=sum(r[arm]=="unknown" for r in allrows)
        accuracy[arm]={"success":successes,"failure":48-successes-unknown,"unknown":unknown,
            "bounds":[successes/48,(successes+unknown)/48]}
    for row in allrows:
        r,i=intervals[row["reasoning"]],intervals[row["iid"]]
        lower.append(r[0]-i[1]);upper.append(r[1]-i[0])
    known=all(l==u for l,u in zip(lower,upper))
    rng=random.Random(seed); lows=[];ups=[]
    if replicates!=10000 or seed!=20261010:raise ValueError("frozen_bootstrap_required")
    for _ in range(replicates):
        indexes=rng.choices(range(48),k=48)
        lows.append(sum(lower[k] for k in indexes)/48);ups.append(sum(upper[k] for k in indexes)/48)
    def percentile(values,q):
        values=sorted(values);p=(len(values)-1)*q;j=int(p)
        return values[j]+(values[min(j+1,len(values)-1)]-values[j])*(p-j)
    return {"denominator":48,"received_rows":len(rows),"accuracy":accuracy,
        "paired_difference_bounds":[sum(lower)/48,sum(upper)/48],
        "paired_point_estimate":sum(lower)/48 if known else None,
        "known_wins":sum(r["reasoning"]=="success" and r["iid"]=="failure" for r in allrows),
        "known_losses":sum(r["reasoning"]=="failure" and r["iid"]=="success" for r in allrows),
        "bootstrap":{"seed":seed,"replicates":replicates,"lower_endpoint_95":[percentile(lows,.025),percentile(lows,.975)],
            "upper_endpoint_95":[percentile(ups,.025),percentile(ups,.975)],
            "interpretation":"paired percentile interval" if known else "descriptive endpoint sensitivity; no missing-at-random estimate or confidence set coverage claim"}}
