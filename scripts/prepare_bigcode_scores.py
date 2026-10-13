"""Prepare all four development payloads after committed generation and scorer release.

No generated/reference program execution. Hidden contents are never printed.
"""
import hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from verifier_study.bigcode_scoring import verify_generation,batches,sha
from bigcode_transport import pack,digest


def committed(name,expected):
    value=subprocess.check_output(["git","-c","safe.directory="+ROOT.as_posix(),"show","HEAD:"+name],cwd=ROOT)
    if hashlib.sha256(value).hexdigest()!=expected:raise ValueError("uncommitted_freeze:"+name)


def main():
    run=ROOT/"runs/bigcode-budget-development-20261010"
    verified=verify_generation(ROOT,run) # First gate; no projection module imported yet.
    release_path=ROOT/"configs/bigcode-scoring-release.json"
    release=json.loads(release_path.read_text())
    if release["status"]!="development_projection_ready":raise ValueError("scorer_release_closed")
    committed(release_path.relative_to(ROOT).as_posix(),sha(release_path))
    for name,h in release["source_sha256"].items():
        if sha(ROOT/name)!=h:raise ValueError("scorer_source_changed")
        committed(name,h)
    for name,h in verified["bindings"].items():committed(name,h)
    integration=ROOT/release["integration_summary"]
    if sha(integration)!=release["integration_summary_sha256"] or json.loads(integration.read_text())["passed"] is not True:
        raise ValueError("integration_not_verified")
    cfg=verified["plan"]["config"]
    source=json.loads((ROOT/"configs/bigcode-public-enrollment.json").read_text())
    if source["revision"]!=cfg["revision"] or source["version"]!=cfg["version"]:raise ValueError("dataset_version_changed")
    if sha(ROOT/cfg["public_cache"])!=cfg["public_cache_sha256"]:raise ValueError("public_cache_changed")
    public={r["task_id"]:r for r in map(json.loads,(ROOT/cfg["public_cache"]).read_text(encoding="utf-8").splitlines())}
    target=run/"score-inputs"
    if target.exists():raise ValueError("payload_directory_already_exists_no_automatic_retry")
    # Persistent exposure intent even if projection/export crashes partway through.
    with (run/"hidden-projection-started.json").open("x",encoding="utf-8") as stream:
        json.dump({"task_ids":verified["plan"]["task_ids"],"source_sha256":source["source_sha256"],
            "boundary":release["read_boundary"],"automatic_retries":0},stream)
    from bigcode_hidden_projection import project
    hidden=project(ROOT/source["raw_cache"],verified["plan"]["task_ids"],source["source_sha256"],source["source_bytes"])
    enrollment={"scope":"visible_selected_answers_only","generation_bindings":verified["bindings"],"batches":batches(verified)}
    target.mkdir(); manifest={"enrollment_sha256":digest(enrollment),"payload_sha256":{},"logical_task_count":48,
        "final_rows_returned":0,"source_sha256":source["source_sha256"],"read_boundary":release["read_boundary"]}
    (target/"enrollment.json").write_text(json.dumps(enrollment,indent=2)+"\n",encoding="utf-8",newline="\n")
    for index in range(4):
        selected=hidden[index*12:(index+1)*12]
        payload=pack(enrollment,index,selected,public)
        path=target/("batch-%d.json"%index)
        path.write_text(json.dumps(payload,indent=2)+"\n",encoding="utf-8",newline="\n")
        manifest["payload_sha256"][str(index)]={"canonical":digest(payload),"file":sha(path)}
    (target/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8",newline="\n")
    print("Exported four sealed development payloads; no program execution or final-row output")

if __name__=="__main__": main()
