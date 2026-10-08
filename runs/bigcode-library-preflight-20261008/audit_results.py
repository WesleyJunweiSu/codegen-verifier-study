"""Saved-evidence audit only. Never imports third-party libraries or executes probes."""
from pathlib import Path
import hashlib
import json
import re
from collections import Counter
from datetime import datetime

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[1]
DATA = RUN / 'linux'
checks = []
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def check(name, condition):
    checks.append({'name': name, 'passed': bool(condition)})
    assert condition, name
def save(name, value):
    (RUN / name).write_bytes((json.dumps(value, indent=2) + '\n').encode())
def seconds(step):
    return (datetime.fromisoformat(step['completed_at'].replace('Z','+00:00')) -
            datetime.fromisoformat(step['started_at'].replace('Z','+00:00'))).total_seconds()

protocol = read(RUN/'protocol.json')
for path, expected in protocol['source_sha256'].items():
    check('frozen-source:'+path, digest(ROOT/path) == expected)
manifest, summary = read(DATA/'manifest.json'), read(DATA/'summary.json')
rows = read(DATA/'probe-results.json')
plan = read(ROOT/'configs/bigcode-library-probes.json')
expected = [(kind, name) for kind, field in [('import','imports'),('operation','operations'),('asset','assets')] for name in plan[field]]
check('all36-unique-fixed-probes-in-order', [(r['kind'],r['name']) for r in rows] == expected and len(expected)==36)
check('all26-imports-pass', Counter(r['status'] for r in rows if r['kind']=='import') == {'pass':26})
check('all8-api-operations-pass', Counter(r['status'] for r in rows if r['kind']=='operation') == {'pass':8})
check('two-assets-blocked', Counter(r['status'] for r in rows if r['kind']=='asset') == {'blocked_asset':2})
check('summary-counts-match', dict(Counter(r['status'] for r in rows)) == summary['status_counts'])
check('started-all36', summary['started_subprocesses']==36 and all(r['started'] for r in rows))
check('no-unexpected-or-timeout', not summary['unexpected_probe_failures'] and all(not r['timed_out'] for r in rows))
check('no-live-child-groups', all(not r['process_group_after_cleanup'] for r in rows))
check('cost-sums-match', abs(sum(r['wall_seconds'] for r in rows)-summary['summed_probe_wall_seconds'])<1e-6)
check('driver-within-bound', 0 < summary['wall_seconds'] <= protocol['limits']['driver_seconds'])
check('no-model-cost', all(summary[k]==0 for k in ['model_calls','output_tokens','gpu_seconds','paid_api_calls']))
check('no-dataset-execution', manifest['dataset_rows_read']==manifest['benchmark_tasks_executed']==0)
check('no-task-readiness-claim', not summary['benchmark_ready'] and not summary['all_tasks_ready'] and not summary['model_accuracy_measured'])
check('same-driver', manifest['driver_sha256']==protocol['source_sha256']['scripts/bigcode_library_preflight.py'])
check('same-config', manifest['config_sha256']==protocol['source_sha256']['configs/bigcode-library-probes.json'])
for row in rows:
    for stream in ('stdout','stderr'):
        record = row[stream+'_log']; path = DATA/record['file']
        check('probe-log:'+record['file'], digest(path)==record['sha256'] and path.stat().st_size==record['bytes'])
for record in manifest['image_metadata']:
    path = DATA/('environment' if record['file'].startswith('flask-mail-build/') else 'image-metadata')/record['file']
    check('image-metadata:'+record['file'], digest(path)==record['sha256'] and path.stat().st_size==record['bytes'])
check('image-requirements', digest(DATA/'image-metadata/requirements.txt')==digest(ROOT/'docker/bigcode-libraries/requirements.txt'))
check('image-constraints', digest(DATA/'image-metadata/constraints.txt')==digest(ROOT/'docker/bigcode-libraries/constraints.txt'))
pins = read(DATA/'image-metadata/pin-audit.json')
check('82-fixed-distributions', len(pins['installed'])==82 and not pins['mismatches'])
check('cpu-tensorflow-only', pins['installed']['tensorflow-cpu']=='2.11.0' and 'tensorflow' not in pins['installed'])
check('flask-mail-preserved', pins['installed']['flask-mail']=='0.9.1')
check('pip-check-pass', (DATA/'image-metadata/pip-check.txt').read_text().strip()=='No broken requirements found.')
source=read(DATA/'environment/flask-mail-build/source.json');wheel=read(DATA/'environment/flask-mail-build/wheel.json')
check('flask-source-identity', source['bytes']==45654 and source['sha256']=='22e5eb9a940bf407bcf30410ecc3708f3c56cc44b29c34e1726fe85006935f41')
report=read(DATA/'image-metadata/pip-install-report.json')
normalize=lambda n:re.sub(r'[-_.]+','-',n).lower()
flask=[r for r in report['install'] if normalize(r['metadata']['name'])=='flask-mail']
check('installed-flask-wheel-identity', len(flask)==1 and flask[0]['download_info']['archive_info']['hashes']['sha256']==wheel['sha256'])
container=read(DATA/'container-inspect.json')[0];image=read(DATA/'image-inspect.json')[0];host=container['HostConfig']
check('correct-image', container['Image']==image['Id'])
check('offline-readonly-unprivileged', host['NetworkMode']=='none' and host['ReadonlyRootfs'] and not host['Privileged'] and host['CapDrop']==['ALL'] and 'no-new-privileges' in host['SecurityOpt'])
check('nonroot-init', container['Config']['User']=='65534:65534' and host['Init'])
check('resource-limits', host['Memory']==host['MemorySwap']==3*1024**3 and host['NanoCpus']==2000000000 and host['PidsLimit']==128 and host['Tmpfs']=={'/tmp':'rw,nosuid,nodev,size=512m'})
check('only-output-host-bind', len(host['Binds'])==1 and host['Binds'][0].endswith('/bigcode-output:/output:rw'))
check('clean-container-exit', container['State']['ExitCode']==0 and not container['State']['OOMKilled'] and not container['State']['Running'])
workflow=read(DATA/'workflow.json');jobmeta=read(DATA/'job-metadata.json');jobs=read(RUN/'github-jobs.json')
check('workflow-source', workflow['source_commit']==jobmeta['GITHUB_SHA']=='9a49292d5f55146a3dec560e3050acf3357ae2de')
check('workflow-id', str(workflow['workflow_id'])==jobmeta['GITHUB_RUN_ID']=='37783663806')
check('job-success', len(jobs)==1 and jobs[0]['conclusion']=='success')
steps=jobs[0]['steps']; build=next(s for s in steps if s['name'].startswith('Build fixed')); execution=next(s for s in steps if s['name'].startswith('Run library'))
job_span=(datetime.fromisoformat(steps[-1]['completed_at'].replace('Z','+00:00'))-datetime.fromisoformat(steps[0]['started_at'].replace('Z','+00:00'))).total_seconds()
analysis={'scope':'synthetic engineering evidence only; zero benchmark outcomes','counts':summary['by_kind'],'installed_distributions':len(pins['installed']),'image_id':image['Id'],'image_bytes':image['Size'],'cost':{'build_step_seconds':seconds(build),'runtime_step_seconds_rounded':seconds(execution),'driver_wall_seconds':summary['wall_seconds'],'summed_probe_wall_seconds':summary['summed_probe_wall_seconds'],'github_job_span_seconds':job_span,'model_calls':0,'output_tokens':0,'gpu_seconds':0,'paid_api_calls':0,'github_currency_charge':'not_queried; do not claim zero hosted-runner billing'},'attempts':1,'repairs_after_execution':0,'blocked_assets':summary['blocked_assets'],'benchmark_ready':False,'accuracy_measured':False,'next_decision':'Pin and provision only required assets; define offline download behavior and real-task scorer validity/missingness. Freeze all48 generation policy before model calls; final100/reserve78 remain sealed.'}
save('analysis.json',analysis)
save('artifact-hashes.json',{p.relative_to(DATA).as_posix():digest(p) for p in sorted(DATA.rglob('*')) if p.is_file()})
save('audit.json',{'scope':'saved files only, no programs executed','checks':checks,'passed':len(checks),'failed':0})
print(json.dumps({'checks_passed':len(checks),'analysis':analysis},indent=2))
