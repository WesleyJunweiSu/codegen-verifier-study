"""Recheck saved literal evidence only; never execute artifact programs."""
import hashlib,json,sys,zipfile
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from bigcode_transport import digest,aggregate_artifacts
R=Path(__file__).parent; A=R/'attempt-1'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
checks={}
def check(k,v):
    checks[k]=bool(v)
    if not v:raise AssertionError(k)
protocol=read(R/'protocol.json'); summary=read(A/'summary.json')
for name,h in protocol['source_sha256'].items():
    check('source:'+name,hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h)
check('source_commit',read(A/'job-metadata.json')['GITHUB_SHA']=='1fa6a7aa716a66babd079ccae99dfa295625a7af')
check('attempt_one',read(A/'job-metadata.json')['GITHUB_RUN_ATTEMPT']=='1')
check('seven_contracts',summary['passed'] and len(summary['checks'])==7 and all(summary['checks'].values()))
payload=read(A/'transport.json')
check('transport_digest',digest(payload)==summary['transport_sha256'])
# Load the frozen literal enrollment; no scorer or artifact program is invoked.
fixture=read(ROOT/'configs/bigcode-batch-fixture.json')
enrollment=fixture['enrollment']
check('enrollment_digest',digest(enrollment)==payload['enrollment_sha256'])
check('aggregate_recomputed',aggregate_artifacts(enrollment,[(0,A/'batch-0/task-results.jsonl')])==read(A/'aggregate.json'))
programs=[read(p) for p in sorted((A/'batch-0').glob('program-*.json'))]
check('program_count',len(programs)==summary['program_runs']==34)
for i,p in enumerate(programs,1):
    check('program:%d'%i,p['program_index']==i and p['native_timeout_seconds']==240 and
        p['worker_exit_code']==0 and not p['outer_watchdog_fired'] and
        not p['live_group_after_cleanup'] and p['child_validity']=='normal' and
        p['suite_counts']['suite_completed'] and p['suite_counts']['tests_run']==1)
check('no_active_program',not (A/'batch-0/active-program.json').exists())
container=read(A/'container-inspect.json')[0];host=container['HostConfig']
check('runtime_isolation',host['NetworkMode']=='none' and host['ReadonlyRootfs'] and host['CapDrop']==['ALL'] and
      'no-new-privileges' in host['SecurityOpt'] and host['PidsLimit']==128 and host['Memory']==3*1024**3 and
      host['MemorySwap']==3*1024**3 and host['NanoCpus']==2*10**9 and container['Config']['User']=='65534:65534')
check('clean_container_exit',container['State']['ExitCode']==0 and not container['State']['OOMKilled'])
check('pins',not read(A/'pin-audit.json')['mismatches'])
check('exit_codes',all((A/f).read_text().strip()=='0' for f in ['run-exit-code.txt','build-exit-code.txt']))
jobs=read(R/'jobs-1.json');steps=jobs[0]['steps']
dt=lambda x:datetime.fromisoformat(x.replace('Z','+00:00'))
seconds=lambda s:(dt(s['completed_at'])-dt(s['started_at'])).total_seconds()
check('job_success',jobs[0]['conclusion']=='success')
archive=ROOT/'data/private/artifacts/bigcode-batch-38402499912.zip'
with zipfile.ZipFile(archive) as z:
    for name in z.namelist():
        if not name.endswith('/'):check('raw:'+name,(A/name).read_bytes()==z.read(name))
result={'status':'completed_first_attempt','source_commit':'1fa6a7aa716a66babd079ccae99dfa295625a7af',
    'workflow_id':38402499912,'synthetic_contracts':7,'synthetic_program_runs':34,
    'host_transport_contracts':5,'host_projection_contracts':3,'unsealed_export_refused':read(R/'unsealed-export-rejection.json')['passed'],
    'driver_seconds':summary['driver_seconds'],'build_step_seconds':seconds(steps[3]),
    'container_step_seconds':seconds(steps[4]),'job_step_span_seconds':(dt(steps[-1]['completed_at'])-dt(steps[0]['started_at'])).total_seconds(),
    'artifact_zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'saved_checks':len(checks),
    'benchmark_tasks_scored':0,'model_calls_in_synthetic_batch':0,'paid_gpu_api_cost':0,'accuracy_improvement':None,
    'cost_note':'Actions dollar billing and host engineering wall time not measured; concurrent real GPU generation accounted separately.',
    'interpretation':'Literal full-cohort missingness, transport and batch execution verified. No external model accuracy or replication result.',
    'limitations':['Same-agent nonblind audit','No adversarial tamper resistance','Projection test uses literal Parquet only; real launch release remains closed','Arrow predicate excludes final rows from returned records, but shared physical pages may transiently decode them; no claim of zero physical decoding']}
(R/'audit-checks.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
(R/'analysis.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
