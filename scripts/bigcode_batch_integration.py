"""One frozen literal12-task transport/kernel/aggregation integration in Docker."""
import argparse,json,hashlib,time,sys,signal
from pathlib import Path
from bigcode_transport import pack,unpack,digest,aggregate_artifacts
from bigcode_score_batch import score_batch
from bigcode_synthetic_preflight import require_container


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--fixture",type=Path);ap.add_argument("--output",type=Path);args=ap.parse_args()
    signal.alarm(600)
    isolation=require_container();f=json.loads(args.fixture.read_text());assert f["scope"]=="literal_batch_transport_only"
    args.output.mkdir(parents=True,exist_ok=True);started=time.monotonic()
    payload=pack(f["enrollment"],0,f["hidden_rows"],f["public"]);frozen_hash=digest(payload)
    path=args.output/"transport.json";path.write_text(json.dumps(payload)+"\n")
    decoded=json.loads(path.read_text());batch,hidden=unpack(decoded,frozen_hash,f["enrollment"])
    rows,stats=score_batch(batch,hidden,args.output/"batch-0")
    result=aggregate_artifacts(f["enrollment"],[(0,args.output/"batch-0/task-results.jsonl")])
    tests={"twelve_expected_outcomes":{r["task_id"]:r["outcomes"] for r in rows}==f["expected"],
        "program_count":stats["program_runs"]==f["expected_program_runs"],
        "full48_denominator":result["denominator"]==48 and result["received_rows"]==12,
        "all_missing_retained":all(all(result["accuracy"][a][k]==v for k,v in counts.items()) for a,counts in f["expected_accuracy"].items()),
        "sharp_bounds":result["paired_difference_bounds"]==f["expected_paired_bounds"],
        "clean_workers":all(p.get("worker_exit_code")==0 and not p.get("outer_watchdog_fired",True) and not p.get("live_group_after_cleanup",[1]) for r in rows for p in r["programs"].values())}
    try:score_batch(batch,hidden,args.output/"batch-0")
    except FileExistsError:tests["retry_refused"]=True
    else:tests["retry_refused"]=False
    summary={"scope":f["scope"],"checks":tests,"passed":all(tests.values()),"driver_seconds":time.monotonic()-started,"program_runs":stats["program_runs"],"transport_sha256":frozen_hash,"fixture_sha256":hashlib.sha256(args.fixture.read_bytes()).hexdigest(),"isolation":isolation,"model_calls":0,"gpu_seconds":0,"paid_gpu_api_cost":0}
    for name,value in [("summary.json",summary),("aggregate.json",result)]: (args.output/name).write_text(json.dumps(value,indent=2)+"\n")
    for name in ("pip-freeze.txt","pin-audit.json"): (args.output/name).write_bytes((Path("/app")/name).read_bytes())
    signal.alarm(0)
    print(json.dumps(summary),flush=True)
    if not summary["passed"]:raise SystemExit(1)
if __name__=="__main__":main()
