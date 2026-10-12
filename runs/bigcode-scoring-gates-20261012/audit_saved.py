"""Audit saved native lifecycle observations only. Never execute fixture code."""
from pathlib import Path
import hashlib,json,sys
root=Path(__file__).resolve().parent; repo=root.parent.parent; art=root/"attempt-1"
read=lambda name:json.loads((art/name).read_text())
checks=[]
def check(name,value): checks.append({"check":name,"passed":bool(value)})
p=json.loads((root/"protocol.json").read_text()); f=json.loads((repo/"configs/bigcode-child-status-fixtures.json").read_text())
s=read("summary.json");rows=[json.loads(x) for x in (art/"task-results.jsonl").read_text().splitlines()]
check("2/2 contracts",s["passed"]==s["total"]==2)
check("four programs",s["program_runs"]==4==sum(len(r["programs"]) for r in rows))
check("fixed task order",[r["id"] for r in rows]==[t["id"] for t in f["tasks"]])
check("within driver budget",s["driver_seconds"]<=600)
check("no model or paid compute",all(s[k]==0 for k in ("model_calls","gpu_seconds","output_tokens","paid_gpu_api_cost")))
check("fixture source",s["fixture_sha256"]==p["source_sha256"]["configs/bigcode-child-status-fixtures.json"])
check("driver source",s["driver_sha256"]==p["source_sha256"]["scripts/bigcode_scoring_runtime.py"])
check("job source",read("job-metadata.json")["GITHUB_SHA"]=="440298f83966921919d8923f6b0a7410c43467ca")
for row,task in zip(rows,f["tasks"]):
    check(row["id"]+" outcome",{k:v["outcome"] for k,v in row["outcomes"].items()}==task["expected"])
    check(row["id"]+" classification",{k:v["child_validity"] for k,v in row["programs"].items()}==task["expected_child_validity"])
    for arm,v in row["programs"].items():
        name=row["id"]+"/"+arm
        code=task["reference"] if arm=="reference" else task["arms"][arm]["selected"]
        check(name+" code/test hashes",v["code_sha256"]==hashlib.sha256(code.encode()).hexdigest() and v["test_code_sha256"]==hashlib.sha256(task["test_code"].encode()).hexdigest())
        check(name+" healthy outer",v["worker_exit_code"]==0 and not v["outer_watchdog_fired"] and not v["live_group_after_cleanup"])
        check(name+" native240",v["native_timeout_seconds"]==240)
        check(name+" exact arguments",v["native_arguments"]=={"max_as_limit":None,"max_data_limit":None,"max_stack_limit":None,"min_time_limit":10,"gt_time_limit":60})
        check(name+" environment",v["environment"]=={"TZ":"UTC","OMP_NUM_THREADS":"1","TF_ENABLE_ONEDNN_OPTS":"0","PYTHONHASHSEED":"0"})
        check(name+" original NLTK",v["nltk_original_function_preserved"])
        check(name+" one dead child",len(v["native_children"])==1 and not v["native_children"][0]["alive_after_evaluation"])
crash=rows[0]["programs"]["reasoning"];deadline=rows[0]["programs"]["iid"]
check("crash and deadline same misleading native label",crash["raw_status"]==deadline["raw_status"]=="timeout")
check("early crash code7",crash["native_children"][0]["exit_code"]==7 and not crash["native_children"][0]["termination_requested"] and crash["native_children"][0]["joins"][0]["elapsed_seconds"]<241)
check("deadline parent termination",deadline["native_children"][0]["termination_requested"] and deadline["native_children"][0]["joins"][0]["alive"] and deadline["native_children"][0]["joins"][0]["elapsed_seconds"]>=241)
check("invalid reference prevented candidates",list(rows[1]["programs"])==["reference"])
c=read("container-inspect.json")[0];h=c["HostConfig"]
for k,v in {"NetworkMode":"none","ReadonlyRootfs":True,"Memory":3221225472,"MemorySwap":3221225472,"PidsLimit":128,"NanoCpus":2000000000,"Init":True}.items(): check(k,h[k]==v)
check("nonroot",c["Config"]["User"]=="65534:65534")
check("no caps or escalation",h["CapDrop"]==["ALL"] and "no-new-privileges" in h["SecurityOpt"])
check("clean container",c["State"]["ExitCode"]==0 and not c["State"]["OOMKilled"])
check("82 unchanged pins",len(read("pin-audit.json")["installed"])==82 and not read("pin-audit.json")["mismatches"])
result={"scope":"saved-only same-agent audit","checks":checks,"passed":sum(c["passed"] for c in checks),"total":len(checks)}
(root/"artifact-audit.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(result["passed"],"/",result["total"])
for c in checks:
    if not c["passed"]: print(c["check"])
if result["passed"]!=result["total"]:sys.exit(1)
