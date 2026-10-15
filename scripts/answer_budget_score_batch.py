"""Frozen three-arm, twelve-task answer-budget scoring kernel.

The CLI verifies the sealed transport before calling this kernel. Real program
execution is refused outside restricted Linux Docker.
"""
import hashlib
import json
import os
from pathlib import Path
import time
import bigcode_selected_scorer as base
from bigcode_scoring_runtime import run_program


def durable(path,value):
    with Path(path).open("x",encoding="utf-8") as stream:
        json.dump(value,stream,ensure_ascii=False);stream.write("\n");stream.flush();os.fsync(stream.fileno())


def score_batch(batch, hidden_rows, output, evaluate=run_program, clock=time.monotonic):
    base.require_container()
    tasks=batch["tasks"]
    if (len(tasks)!=12 or batch["driver_seconds"]!=3300 or batch["max_program_runs"]!=48
            or batch["max_attempts"]!=1 or batch["batch_index"] not in range(4)):
        raise ValueError("fixed_batch_limits_required")
    ids=[t["task_id"] for t in tasks]
    hidden={r["task_id"]:r for r in hidden_rows}
    if len(set(ids))!=12 or len(hidden_rows)!=12 or set(hidden)!=set(ids):
        raise ValueError("bundle_task_mismatch")
    for task in tasks:
        if len(task["arm_order"])!=3 or set(task["arm_order"])!={"original","no_trace","reserved"} or len(task["decisions"])!=3:
            raise ValueError("invalid_arm_order")
        if [d["arm"] for d in task["decisions"]]!=task["arm_order"] or any(d["task_id"]!=task["task_id"] for d in task["decisions"]):
            raise ValueError("decision_task_mismatch")
        for choice in task["decisions"]:
            if type(choice["generation_complete"]) is not bool or (choice["code"] is not None and
                    (not isinstance(choice["code"],str) or not choice["generation_complete"])):
                raise ValueError("invalid_selected_decision")
        row=hidden[task["task_id"]]
        if set(row)!={"task_id","code_prompt","canonical_solution","test_code"} or any(not isinstance(row[k],str) for k in row):
            raise ValueError("unexpected_bundle_fields")
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    # A crash or completed attempt both prohibit silent rerun of this batch.
    durable(output/"started.json",{"batch_index":batch["batch_index"],"task_ids":ids,"max_attempts":1})
    started=clock();count=0;results=[]
    def execute(tid,arm,code,test,entry):
        nonlocal count
        if not base.program_fits(clock()-started,3300,count,48):
            return {"raw_status":"not_run","reason":"full_program_budget_unavailable"}
        count+=1
        key={"task_id":tid,"arm":arm,"program_index":count,"code_sha256":hashlib.sha256(code.encode()).hexdigest(),"test_code_sha256":hashlib.sha256(test.encode()).hexdigest()}
        durable(output/"active-program.json",key)
        tick=clock()
        try:
            result=evaluate(code,test,entry)
        except Exception as exc:
            result={"raw_status":"wrapper_exception","error_type":type(exc).__name__}
        result=dict(result,**key,driver_program_seconds=clock()-tick)
        durable(output/("program-%03d.json"%count),result)
        (output/"active-program.json").unlink()
        return result
    for task in tasks:
        tid=task["task_id"];h=hidden[tid]
        reference=execute(tid,"reference",h["code_prompt"]+h["canonical_solution"],h["test_code"],task["entry_point"])
        result={"task_id":tid,"programs":{"reference":reference},"outcomes":{},"reasons":{}}
        for choice in task["decisions"]:
            arm=choice["arm"];candidate=None
            if base.valid_pass(reference) and choice["code"] is not None:
                candidate=execute(tid,arm,choice["code"],h["test_code"],task["entry_point"])
                result["programs"][arm]=candidate
            outcome=base.candidate_outcome(reference,candidate,choice["generation_complete"],choice["code"] is not None)
            result["outcomes"][arm]=outcome["outcome"];result["reasons"][arm]=outcome["reason"]
        with (output/"task-results.jsonl").open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(result)+"\n");stream.flush();os.fsync(stream.fileno())
        results.append(result)
    summary={"batch_index":batch["batch_index"],"task_count":12,"program_runs":count,"driver_seconds":clock()-started,"max_attempts":1}
    durable(output/"summary.json",summary)
    return results,summary
