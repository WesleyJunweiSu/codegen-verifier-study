"""Observe native evaluator process lifecycle without altering upstream source.

Reuse the frozen October11 adapter. Only literal synthetic CLI enabled here.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import hashlib

import bigcode_selected_scorer as base


def child_validity(result):
    children = result.get("native_children", [])
    if len(children) != 1:
        return "unknown_child_observation"
    child = children[0]
    joins = child.get("joins", [])
    if not joins or child.get("alive_after_evaluation") is not False:
        return "unknown_child_observation"
    if child.get("exit_code") == 0 and not child.get("termination_requested"):
        # Upstream can label an uninitialized status timeout even on exit(0).
        return "normal" if result.get("raw_status") != "timeout" else "unknown_uninitialized_status"
    exhausted = (result.get("raw_status") == "timeout"
        and joins[0].get("alive") is True and joins[0].get("elapsed_seconds", 0) >= 241
        and child.get("termination_requested") is True
        and child.get("exit_code") in (-15, -9)
        and result.get("suite_counts", {}).get("suite_completed") is not True)
    if exhausted:
        return "native_deadline"
    return "unknown_child_crash_or_cleanup"


def checked(result):
    result = dict(result)
    validity = child_validity(result)
    result["child_validity"] = validity
    if validity not in ("normal", "native_deadline"):
        result["observer_error"] = result.get("observer_error") or validity
    return result



def join_until_exit(native_join, exit_code, timeout, clock=time.monotonic):
    # A crashed child can leave a Manager orphan holding its sentinel pipe.
    # Preserve the requested deadline, but also check waitpid-backed exitcode.
    deadline=None if timeout is None else clock()+max(0,timeout)
    while True:
        wait=.1 if deadline is None else max(0,min(.1,deadline-clock()))
        native_join(wait)
        if exit_code() is not None or (deadline is not None and clock()>=deadline):
            return


def worker(root):
    base.require_container()
    import bigcodebench.eval as evaluator
    original_factory = evaluator.multiprocessing.Process
    tracked = []

    def factory(*args, **kwargs):
        process = original_factory(*args, **kwargs)
        if kwargs.get("target") is not evaluator.unsafe_execute:
            return process
        record = {"joins": [], "termination_requested": False}
        tracked.append((process, record))
        native_start, native_join = process.start, process.join
        native_terminate, native_kill = process.terminate, process.kill
        started = None

        def start(*a, **k):
            nonlocal started
            started = time.monotonic()
            return native_start(*a, **k)

        def join(*a, **k):
            timeout=k.get("timeout", a[0] if a else None)
            value = join_until_exit(native_join, lambda: process.exitcode, timeout)
            record["joins"].append({"requested_timeout_seconds": timeout, "poll_seconds": .1, "elapsed_seconds": time.monotonic()-started,
                "alive": process.is_alive(), "exit_code": process.exitcode})
            return value

        def terminate(*a, **k):
            record["termination_requested"] = True
            return native_terminate(*a, **k)

        def kill(*a, **k):
            record["termination_requested"] = True
            return native_kill(*a, **k)

        process.start, process.join = start, join
        process.terminate, process.kill = terminate, kill
        return process

    evaluator.multiprocessing.Process = factory
    try:
        base.worker(json.loads((root / "case.json").read_text()), root)
        result = json.loads((root / "result.json").read_text())
        result["native_children"] = []
        for process, record in tracked:
            record.update(exit_code=process.exitcode, alive_after_evaluation=process.is_alive())
            result["native_children"].append(record)
        base.write_json(root / "result.json", result)
    finally:
        evaluator.multiprocessing.Process = original_factory


def run_program(code, test_code, entry_point="f"):
    # Route each fresh worker to this wrapper; the frozen worker/evaluator remain unchanged.
    previous = base.__file__
    base.__file__ = __file__
    try:
        return checked(base.run_program(code, test_code, entry_point))
    finally:
        base.__file__ = previous


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker",type=Path)
    parser.add_argument("--fixtures",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    isolation=base.require_container()
    if args.worker:
        worker(args.worker); return
    fixtures=json.loads(args.fixtures.read_text())
    assert fixtures["scope"] == "literal_child_status_only" and len(fixtures["tasks"])==2
    args.output.mkdir(parents=True,exist_ok=True)
    start=time.monotonic(); count=0; results=[]
    def evaluate(code,test):
        nonlocal count
        if not base.program_fits(time.monotonic()-start,600,count,6):
            return {"raw_status":"not_run","reason":"budget"}
        count+=1
        return run_program(code,test)
    for task in fixtures["tasks"]:
        result=base.run_task(task,evaluate)
        result["expected"]=task["expected"]
        result["contract_passed"]=(
            {k:v["outcome"] for k,v in result["outcomes"].items()}==task["expected"]
            and {k:v.get("child_validity") for k,v in result["programs"].items()}==task["expected_child_validity"]
            and all(v.get("worker_exit_code")==0 and not v.get("outer_watchdog_fired",True)
                    and not v.get("live_group_after_cleanup",["missing"]) for v in result["programs"].values()))
        results.append(result)
        with (args.output/"task-results.jsonl").open("a") as stream: stream.write(json.dumps(result)+"\n")
        print(task["id"],result["contract_passed"],flush=True)
    base.write_json(args.output/"summary.json",{"scope":fixtures["scope"],"passed":sum(x["contract_passed"] for x in results),
        "total":2,"program_runs":count,"driver_seconds":time.monotonic()-start,"isolation":isolation,
        "fixture_sha256":hashlib.sha256(args.fixtures.read_bytes()).hexdigest(),
        "driver_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "python":sys.version,"model_calls":0,"gpu_seconds":0,"output_tokens":0,"paid_gpu_api_cost":0})
    for name in ("pip-freeze.txt","pin-audit.json","pip-install-report.json"):
        (args.output/name).write_bytes((Path("/app")/name).read_bytes())
    if not all(x["contract_passed"] for x in results): raise SystemExit(1)

if __name__ == "__main__": main()
