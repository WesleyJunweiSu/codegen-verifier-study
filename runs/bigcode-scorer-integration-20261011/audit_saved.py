"""Read saved synthetic artifacts only; never execute fixture code."""
import hashlib
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parent
repo=root.parent.parent
artifact=root / "attempt-1"
checks=[]
def check(name, condition):
    checks.append({"check":name,"passed":bool(condition)})
def read(name):
    return json.loads((artifact/name).read_text(encoding="utf-8"))
fixture=json.loads((repo/"configs/bigcode-scorer-fixtures.json").read_text())
protocol=json.loads((root/"protocol.json").read_text())
summary=read("summary.json")
rows=[json.loads(line) for line in (artifact/"task-results.jsonl").read_text().splitlines()]
check("eight fixed tasks in original order",[r["id"] for r in rows]==[t["id"] for t in fixture["tasks"]])
check("all frozen outcome contracts",summary["passed"]==summary["total"]==8)
check("sixteen actual program runs",summary["program_runs"]==16==sum(len(r["programs"]) for r in rows))
check("budget",summary["driver_seconds"]<=600)
check("no model/GPU/API use",all(summary[k]==0 for k in ("model_calls","output_tokens","gpu_seconds","paid_api_gpu_cost")))
check("fixture identity",summary["fixture_sha256"]==protocol["source_sha256"]["configs/bigcode-scorer-fixtures.json"])
check("driver identity",summary["driver_sha256"]==protocol["source_sha256"]["scripts/bigcode_selected_scorer.py"])
check("job source",read("job-metadata.json")["GITHUB_SHA"]=="0c85f05b68903d2d0b132f46f7edbb30f9c8f5ad")
for row,task in zip(rows,fixture["tasks"]):
    check(row["id"]+" outcomes",{k:v["outcome"] for k,v in row["outcomes"].items()}==task["expected"])
    if not task["expected_reference_valid"]:
        check(row["id"]+" no candidates executed",list(row["programs"])==["reference"])
    for arm,result in row["programs"].items():
        prefix=row["id"]+"/"+arm
        code=task["reference"] if arm=="reference" else task["arms"][arm]["selected"]
        check(prefix+" exact program",result["code_sha256"]==hashlib.sha256(code.encode()).hexdigest())
        check(prefix+" exact test",result["test_code_sha256"]==hashlib.sha256(task["test_code"].encode()).hexdigest())
        check(prefix+" worker clean",result["worker_exit_code"]==0 and not result["outer_watchdog_fired"] and not result["live_group_after_cleanup"] and not result.get("observer_error"))
        check(prefix+" native timeout",result["native_timeout_seconds"]==240)
        check(prefix+" native arguments",result["native_arguments"]=={"max_as_limit":None,"max_data_limit":None,"max_stack_limit":None,"min_time_limit":10,"gt_time_limit":60})
        check(prefix+" early environment",result["environment"]=={"TZ":"UTC","OMP_NUM_THREADS":"1","TF_ENABLE_ONEDNN_OPTS":"0","PYTHONHASHSEED":"0"})
        check(prefix+" native NLTK",result["nltk_original_function_preserved"] is True)
        if arm!="reference" and row["outcomes"][arm]["outcome"]=="success":
            c=result["suite_counts"]
            check(prefix+" complete positive suite",c["loaded"]==c["tests_run"]==c["stopped"] and c["loaded"]>0 and c["suite_completed"])
container=read("container-inspect.json")[0]
h=container["HostConfig"]
for key,value in {"NetworkMode":"none","ReadonlyRootfs":True,"Memory":3221225472,"MemorySwap":3221225472,"PidsLimit":128,"NanoCpus":2000000000,"Init":True}.items():
    check("Docker "+key,h[key]==value)
check("Docker nonroot",container["Config"]["User"]=="65534:65534")
check("Docker caps",h["CapDrop"]==["ALL"] and "no-new-privileges" in h["SecurityOpt"])
check("container success",container["State"]["ExitCode"]==0 and not container["State"]["OOMKilled"])
check("pip pins",len(read("pin-audit.json")["installed"])==82 and not read("pin-audit.json")["mismatches"])
for name in ("build-exit-code.txt","run-exit-code.txt"):
    check(name,(artifact/name).read_text().strip()=="0")
result={"scope":"saved artifacts only; same-agent review, not independent validation","checks":checks,"passed":sum(c["passed"] for c in checks),"total":len(checks)}
(root/"artifact-audit.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(result["passed"],"/",result["total"])
for c in checks:
    if not c["passed"]: print(c["check"])
if result["passed"]!=result["total"]: sys.exit(1)
