"""One bounded completion handoff for the frozen October15 run.

Wait for its seal, commit it, export only the existing development cache, dispatch
the isolated scorer once, retrieve results, audit and push. No model generation,
local candidate execution, scorer retries or new experiments.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from answer_budget_recovery import OUT,REC,read,save,sha,utc,audit_seal

FIN=OUT/'completion'
REPO='WesleyJunweiSu/codegen-verifier-study'
WORKFLOW='answer-budget-score.yml'
RUN='bigcode-answer-budget-20261015'

def git(*args):
    return subprocess.check_output(['git','-c','safe.directory='+ROOT.as_posix(),*args],cwd=ROOT,text=True,timeout=120).strip()

def command(*args):
    subprocess.run([sys.executable,'-B','-X','utf8',*args],cwd=ROOT,check=True,timeout=600)

class GitHub:
    def __init__(self):
        env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never')
        result=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\n\n',capture_output=True,text=True,env=env,check=True)
        credential=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
        self.headers={'Authorization':'Bearer '+credential['password'],'Accept':'application/vnd.github+json','User-Agent':'Codex-research'}
    def call(self,path,body=None):
        data=None if body is None else json.dumps(body).encode()
        req=urllib.request.Request('https://api.github.com/repos/'+REPO+path,data=data,headers={**self.headers,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=45) as response:
            raw=response.read()
            return json.loads(raw) if raw else {'status':response.status}
    def private(self):
        info=self.call('')
        if info['full_name']!=REPO or info['private'] is not True:raise ValueError('repository_not_private')
        return {'full_name':info['full_name'],'private':True,'default_branch':info['default_branch'],'verified_utc':utc()}

def event(status,**extra):
    value={'status':status,'time_utc':utc(),**extra}
    save(FIN/'status.json',value)
    save(OUT/'continuation-state.json',{**value,'completion_pid':os.getpid(),
        'recovery_progress_path':'recovery-01/progress.json','completion_status_path':'completion/status.json',
        'original_root_journals_historical':True,'no_automatic_retries':True,
        'resume':'Check actual processes and completion status before any action. Do not duplicate the generator, handoff, export or scoring dispatch. A recorded failure requires review; completed artifacts remain immutable.'})
    print(json.dumps(value),flush=True)

def commit_push(api,message,paths):
    # Explicit scoped paths; do not include unrelated agent/user changes.
    allowed={'https://github.com/'+REPO+'.git','https://github.com/'+REPO,
             'git@github.com:'+REPO+'.git','ssh://git@github.com/'+REPO+'.git'}
    destinations=git('remote','get-url','--push','--all','origin').splitlines()
    if len(destinations)!=1 or destinations[0] not in allowed:
        raise ValueError('origin_repository_identity_changed')
    git('add','--',*paths)
    if git('diff','--cached','--name-only'):
        staged=git('diff','--cached','--name-only').splitlines()
        if any(not any(n==p or n.startswith(p.rstrip('/')+'/') for p in paths) for n in staged):
            raise ValueError('unrelated_staged_changes')
        git('commit','-m',message)
    visibility=api.private();save(FIN/'private-visibility.json',visibility)
    git('push','origin','HEAD:main')
    commit=git('rev-parse','HEAD')
    if git('ls-remote','origin','refs/heads/main').split()[0]!=commit:raise ValueError('remote_commit_mismatch')
    return commit

def wait_generation():
    deadline=datetime.fromisoformat(read(REC/'recovery-review.json')['absolute_deadline_utc']).timestamp()+120
    while time.time()<deadline:
        if (REC/'failure.json').exists():raise ValueError('recovery_failed_no_automatic_retry')
        if (OUT/'decision-freeze.json').exists() and not (REC/'session-active.json').exists():
            return audit_seal()
        time.sleep(30)
    raise TimeoutError('generation_not_closed_by_original_deadline')

def append_result_notes(analysis):
    agg=analysis['aggregate']
    counts='; '.join(a+': '+str(v['success'])+' success/'+str(v['failure'])+' failure/'+str(v['unknown'])+' unknown' for a,v in agg['accuracy'].items())
    comparisons=[]
    for name,c in agg['contrasts'].items():
        bounds=c['paired_difference_bounds']
        comparisons.append(f"{name}: {c['known_wins']} known wins/{c['known_losses']} losses; full48 bounds [{100*bounds[0]:.2f},{100*bounds[1]:.2f}] percentage points")
    coverage='All48 scoring rows received' if analysis.get('all_scoring_rows_received') else 'Scoring is incomplete; absent rows retained as unknown, operational review required'
    note='\n\n## 2026-10-15 answer-budget scoring attempt and evidence audit\n\n'+counts+'. '+'. '.join(comparisons)+'. '+coverage+'. All48 retained, interrupted509reserved unknown; reused65 controls. Adaptive exposed development, not independent replication or equal compute/content causality. Bounds are identification bounds, not confidence intervals; bootstrap endpoint sensitivity is separate. Costs include interrupted-call bounds and both sessions. See docs/answer-budget-results.md and runs/'+RUN+'/development-analysis.json. Original final100/reserve78/confirmation remain protected. No automatic model/scoring retry or additional experiment.\n'
    with (ROOT/'PROGRESS.md').open('a',encoding='utf-8',newline='\n') as f:f.write(note)
    with (ROOT/'docs/claim-ledger.md').open('a',encoding='utf-8',newline='\n') as f:f.write(note)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--start',action='store_true');args=parser.parse_args()
    if not args.start:raise ValueError('explicit_start_required')
    FIN.mkdir(exist_ok=True)
    # A second launch, including after uncertainty, is refused.
    with (FIN/'started.json').open('x',encoding='utf-8') as f:
        json.dump({'pid':os.getpid(),'started_utc':utc(),'source_commit':git('rev-parse','HEAD'),'max_dispatches':1,'no_automatic_retries':True},f)
    api=None
    try:
        api=GitHub();save(FIN/'private-visibility.json',api.private())
        from answer_budget_real_score import verify_release
        verify_release(ROOT)
        event('waiting_for_existing_generation_seal',absolute_deadline_utc=read(REC/'recovery-review.json')['absolute_deadline_utc'])
        wait_generation()
        event('generation_sealed')
        generation_commit=commit_push(api,'Seal recovered answer-budget generations before scoring',['runs/'+RUN])
        audit_seal(require_committed=True)
        event('generation_committed',commit=generation_commit)
        command('scripts/prepare_answer_budget_scores.py')
        command('scripts/answer_budget_real_score.py','validate','--root',str(ROOT))
        with (OUT/'scoring-dispatch-intent.json').open('x',encoding='utf-8') as f:
            json.dump({'workflow':WORKFLOW,'max_dispatches':1,'batches':[0,1,2,3],'generation_commit':generation_commit,'created_utc':utc(),'max_programs':192,'max_driver_seconds':13200},f,indent=2)
        event('payload_prepared')
        source=commit_push(api,'Freeze three-arm scoring payload and one dispatch',['runs/'+RUN])
        recent=api.call('/actions/workflows/'+WORKFLOW+'/runs?per_page=10')['workflow_runs']
        if recent:raise ValueError('workflow_already_dispatched_no_retry')
        api.private()
        event('dispatch_in_progress',source_commit=source)
        # Mark intent durably before the mutation. An uncertain response is fatal.
        with (FIN/'dispatch-started.json').open('x',encoding='utf-8') as f:json.dump({'source_commit':source,'time_utc':utc()},f)
        response=api.call('/actions/workflows/'+WORKFLOW+'/dispatches',{'ref':'main','inputs':{'input_run':RUN}})
        save(FIN/'dispatch-response.json',response)
        if response!={'status':204}:raise ValueError('dispatch_response_unexpected')
        run=None;discover_deadline=time.monotonic()+600
        while time.monotonic()<discover_deadline:
            choices=[r for r in api.call('/actions/workflows/'+WORKFLOW+'/runs?per_page=10')['workflow_runs'] if r['head_sha']==source]
            if len(choices)>1:raise ValueError('duplicate_workflow_detected')
            if choices:run=choices[0];break
            time.sleep(15)
        if run is None:raise TimeoutError('accepted_dispatch_not_found_no_redispatch')
        runid=run['id'];event('scoring_running',workflow_id=runid,source_commit=source,url=run['html_url'])
        scoring_deadline=time.monotonic()+5400
        while run['status']!='completed' and time.monotonic()<scoring_deadline:
            time.sleep(30);run=api.call('/actions/runs/'+str(runid))
        save(OUT/'scoring-workflow.json',{k:run[k] for k in ('id','status','conclusion','head_sha','html_url','created_at','updated_at','run_attempt')})
        if run['status']!='completed':raise TimeoutError('scoring_still_running_no_cancel_or_retry')
        jobs=api.call('/actions/runs/'+str(runid)+'/jobs?per_page=100');save(OUT/'scoring-jobs.json',jobs)
        artifacts=api.call('/actions/runs/'+str(runid)+'/artifacts?per_page=100')['artifacts'];save(OUT/'scoring-artifact-list.json',artifacts)
        for index in range(4):
            matches=[a for a in artifacts if a['name']=='answer-budget-'+str(index) and not a['expired']]
            if len(matches)!=1:raise ValueError('missing_or_duplicate_batch_artifact:'+str(index))
            path=ROOT/'data/private/artifacts'/f'answer-budget-{runid}-{index}.zip'
            if path.exists():raise ValueError('artifact_already_downloaded')
            command('scripts/github_ops.py','download','--artifact-id',str(matches[0]['id']),'--output',str(path))
            target=OUT/'scoring-artifacts'/('batch'+str(index))
            if target.exists():raise ValueError('artifact_already_imported')
            command('scripts/import_artifact.py',str(path),str(target),'--workflow-id',str(runid),'--commit',source)
        event('artifacts_received',workflow_id=runid,workflow_conclusion=run['conclusion'])
        command('scripts/analyze_answer_budget.py','--workflow-id',str(runid),'--source-commit',source,'--report')
        analysis=read(OUT/'development-analysis.json')
        append_result_notes(analysis)
        event('scoring_audited',workflow_id=runid,accuracy=analysis['aggregate']['accuracy'])
        final=commit_push(api,'Record answer-budget accuracy, paired matrices and all run costs',
            ['runs/'+RUN,'docs/answer-budget-results.md','PROGRESS.md','docs/claim-ledger.md'])
        event('complete_pushed' if analysis.get('all_scoring_rows_received') else 'partial_scoring_pushed_requires_review',workflow_id=runid,result_commit=final,private=True,accuracy=analysis['aggregate']['accuracy'])
        # Final receipt is separate from the commit it identifies.
        print('Completed private push: '+final,flush=True)
    except BaseException as exc:
        save(FIN/'failure.json',{'type':type(exc).__name__,'message':str(exc),'time_utc':utc(),'automatic_retry':False})
        event('failed_requires_review',error_type=type(exc).__name__,message=str(exc))
        # Save raw failure evidence to the authorized private repo if it is safe.
        if api is not None:
            try:commit_push(api,'Preserve answer-budget completion failure without retry',['runs/'+RUN])
            except Exception as push_error:print('Failure evidence remains local: '+type(push_error).__name__,flush=True)
        raise

if __name__=='__main__':main()
