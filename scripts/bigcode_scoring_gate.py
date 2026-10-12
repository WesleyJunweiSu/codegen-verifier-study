"""Export visible-only four-batch enrollment after committed generation seal.

This command never opens benchmark Parquet, reference solutions or hidden tests.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from verifier_study.bigcode_scoring import verify_generation,batches

def main():
    run=ROOT/"runs/bigcode-budget-development-20261010"
    verified=verify_generation(ROOT,run)
    for name,h in verified["bindings"].items():
        committed=subprocess.check_output(["git","-c","safe.directory="+ROOT.as_posix(),"show","HEAD:"+name],cwd=ROOT)
        if hashlib.sha256(committed).hexdigest()!=h:raise ValueError("generation_seal_not_committed:"+name)
    payload={"scope":"visible_selected_answers_only","generation_bindings":verified["bindings"],
        "batches":batches(verified),"hidden_data_read":False,"scoring_launch_ready":False,
        "remaining_gate":"Separately verified/frozen hidden projection and restricted-container batch transport required"}
    path=run/"score-enrollment.json"
    with path.open("x",encoding="utf-8",newline="\n") as f:json.dump(payload,f,indent=2);f.write("\n")
    print("Wrote four fixed visible-only batches; no hidden scoring launched")
if __name__=="__main__": main()
