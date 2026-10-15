"""One reviewed recovery, no retry of the interrupted call; no task execution.

Original journals stay immutable. The only schedule deletion is the lost answer
call. All downtime counts against the original absolute eight-hour deadline.
The CPU-only audit_seal is also used by the isolated scoring release.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from verifier_study.answer_budget import call_input, decisions, verify_rows
from verifier_study.bigcode_budget import digest

OUT = ROOT / 'runs/bigcode-answer-budget-20261015'
REC = OUT / 'recovery-01'
PARENT = ROOT / 'runs/bigcode-budget-development-20261010'

def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p): return [json.loads(x) for x in Path(p).read_text(encoding='utf-8').splitlines() if x] if Path(p).exists() else []
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def utc(): return datetime.now(timezone.utc).isoformat()
def rel(p): return Path(p).relative_to(ROOT).as_posix()
def save(p, value):
    p = Path(p); tmp = p.with_suffix(p.suffix + '.tmp')
    with tmp.open('wb') as f:
        f.write((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode()); f.flush(); os.fsync(f.fileno())
    tmp.replace(p)
def append(p, value):
    with Path(p).open('ab') as f:
        f.write((json.dumps(value,ensure_ascii=False)+'\n').encode()); f.flush(); os.fsync(f.fileno())
def check_bindings(bindings, committed=False):
    for name, h in bindings.items():
        if sha(ROOT/name) != h: raise ValueError('changed:'+name)
        if committed:
            raw = subprocess.check_output(['git','-c','safe.directory='+ROOT.as_posix(),'show','HEAD:'+name],cwd=ROOT)
            if hashlib.sha256(raw).hexdigest() != h: raise ValueError('not_committed:'+name)

def effective_plan(plan, first, active, inputs):
    """Only the next lost answer can be excluded, never an outcome-selected key."""
    verify_rows(plan, inputs, first)
    n = len(first)
    if n != 31 or len(plan['schedule']) != 127: raise ValueError('unexpected_recovery_checkpoint')
    call = plan['schedule'][n]
    if call['task_id'] != 'BigCodeBench/509' or call['stage'] != 'reserved_answer': raise ValueError('wrong_interrupted_call')
    if any(active.get(k) != v for k,v in call.items()): raise ValueError('active_call_changed')
    ids, _ = call_input(call, inputs, first,plan['close_id'],plan['forced_suffix'],plan['newlines'],plan['sampling']['eos_token_id'])
    if active['input_tokens'] != len(ids) or active['input_ids_sha256'] != digest(ids): raise ValueError('active_input_changed')
    result = dict(plan, schedule=plan['schedule'][:n]+plan['schedule'][n+1:],
                  max_new_output_tokens=plan['max_new_output_tokens']-call['max_new_tokens'])
    return result

def verify_recovery(committed=False):
    review = read(REC/'recovery-review.json')
    if review['automatic_retries'] != 0 or review['skipped_schedule_indexes'] != [31]: raise ValueError('recovery_policy_changed')
    check_bindings(review['bindings'],committed)
    p = read(OUT/'plan.json')
    ins = {(i['task_id'],i['arm']):i for i in read(PARENT/'inputs.json')}
    first = rows(OUT/'generations.jsonl')
    ep = effective_plan(p, first, read(OUT/'active-call.json'), ins)
    if ep != read(REC/'effective-plan.json'): raise ValueError('overlay_changed')
    original_start = datetime.fromisoformat(read(OUT/'session-active.json')['started_utc'])
    expected_deadline = original_start+timedelta(seconds=p['config']['cumulative_session_seconds'])
    if datetime.fromisoformat(review['absolute_deadline_utc']) != expected_deadline: raise ValueError('budget_reset')
    if review['lost_output_token_bounds'] != [0,1024] or review['lost_input_tokens'] != 3610: raise ValueError('lost_cost_changed')
    check_bindings({**p['source_sha256'],**p['parent_bindings'],
        rel(OUT/'cached-generations.json'):p['cache_sha256'],rel(PARENT/'inputs.json'):p['parent_inputs_sha256']},committed)
    return ep,ins,read(OUT/'cached-generations.json'),first,review

def audit_seal(require_committed=False):
    """CPU-only verification; local tokenizer replay is separately hash bound."""
    if not (OUT/'decision-freeze.json').exists(): raise ValueError('generation_not_sealed')
    for name in ('active-call.json','session-active.json','execution.lock','failure.json'):
        if (REC/name).exists(): raise ValueError('recovery_not_closed:'+name)
    ep,ins,cached,first,review = verify_recovery(require_committed)
    seal = read(OUT/'decision-freeze.json'); continuation = rows(REC/'generations.jsonl')
    combined = rows(OUT/'combined-generations.jsonl')
    if combined != first+continuation: raise ValueError('combined_rows_changed')
    verify_rows(ep, ins, combined)
    if any(not math.isfinite(r['wall_seconds']) for r in combined): raise ValueError('invalid_cost')
    if seal['status'] not in ('complete_with_interruption','time_budget_exhausted'): raise ValueError('seal_status')
    if seal['status']=='complete_with_interruption' and len(combined)!=126: raise ValueError('incomplete_schedule')
    if seal['new_calls']!=len(combined) or seal['interrupted_calls']!=1 or seal['hidden_labels_read_by_generation'] is not False: raise ValueError('seal_counts')
    observed = sum(r['output_tokens'] for r in combined)
    if seal['new_output_tokens']!=observed or seal['unrecorded_output_token_bounds']!=[0,1024] or observed+1024>323584: raise ValueError('token_ceiling')
    files = {'plan.json':'plan_sha256','combined-generations.jsonl':'generation_sha256',
             'cached-generations.json':'cache_sha256','selected-decisions.json':'decisions_sha256',
             'recovery-01/effective-plan.json':'effective_plan_sha256','recovery-01/recovery-review.json':'recovery_review_sha256'}
    for file,key in files.items():
        if sha(OUT/file)!=seal[key]: raise ValueError('seal_binding:'+file)
    sessions = rows(REC/'sessions.jsonl')
    if len(sessions)!=1 or sessions[0]['status']!=seal['status']: raise ValueError('session_not_closed')
    end = datetime.fromisoformat(sessions[0]['generation_finished_utc'])
    if end>datetime.fromisoformat(review['absolute_deadline_utc']): raise ValueError('deadline_exceeded')
    if seal['status']=='time_budget_exhausted' and (datetime.fromisoformat(review['absolute_deadline_utc'])-end).total_seconds()>3: raise ValueError('premature_budget_seal')
    selected = read(OUT/'selected-decisions.json')
    keys=[(d['task_id'],d['arm']) for d in selected]
    if keys!=[(t,a) for t in ep['task_ids'] for a in ('original','no_trace','reserved')]: raise ValueError('decision_keys')
    interrupted = next(d for d in selected if (d['task_id'],d['arm'])==('BigCodeBench/509','reserved'))
    if interrupted['generation_complete'] or interrupted['code'] is not None or interrupted['source']!='missing': raise ValueError('lost_answer_not_unknown')
    audit=read(OUT/'selection-audit.json')
    bindings={rel(OUT/f):sha(OUT/f) for f in files}
    if audit['passed'] is not True or audit['bindings']!=bindings or audit['rows']!=len(combined) or audit['decisions']!=144: raise ValueError('selection_audit')
    bindings.update(review['bindings'])
    for path in [OUT/'decision-freeze.json',OUT/'selection-audit.json',REC/'generations.jsonl',REC/'sessions.jsonl']:
        if path.exists(): bindings[rel(path)]=sha(path)
    check_bindings(bindings,require_committed)
    return {'plan':ep,'decisions':selected,'inputs':ins,'bindings':bindings}

def generate():
    ep,inputs,cached,first,review=verify_recovery(True)
    import answer_budget as base
    base.verified(True)
    for name in ('execution.lock','session-active.json','active-call.json','failure.json','generations.jsonl','sessions.jsonl'):
        if (REC/name).exists(): raise ValueError('no_automatic_restart:'+name)
    if (OUT/'decision-freeze.json').exists(): raise ValueError('already_sealed')
    free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()[0])
    append(REC/'resource-checks.jsonl',{'time_utc':utc(),'free_mib':free,'guard_mib':9216})
    if free<9216:
        save(REC/'progress.json',{'status':'deferred_insufficient_vram','free_mib':free});return
    deadline=datetime.fromisoformat(review['absolute_deadline_utc'])
    remaining=(deadline-datetime.now(timezone.utc)).total_seconds()
    if remaining<60: raise ValueError('insufficient_original_budget')
    with (REC/'execution.lock').open('x') as f:f.write(str(os.getpid()))
    started=time.monotonic();limit=remaining;allrows=list(first);state='failed';call_timer=None;finished=None
    save(REC/'session-active.json',{'pid':os.getpid(),'started_utc':utc(),'remaining_original_seconds':limit,'source_commit':base.parent.git('rev-parse','HEAD')})
    def hard(kind):
        save(REC/'failure.json',{'type':kind,'time_utc':utc(),'wall_seconds':time.monotonic()-started,'retry':'No automatic restart; preserve active-call cost'});os._exit(124)
    timer=threading.Timer(limit,hard,args=('OriginalGlobalDeadline',));timer.daemon=True;timer.start()
    try:
        base.parent.fingerprints();os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        from verifier_study.generation import LocalCausalLM
        from transformers import StoppingCriteria,StoppingCriteriaList
        model=LocalCausalLM(base.parent.CFG['model_path'],base.parent.CFG['model']);torch=model.torch
        for call in ep['schedule'][len(first):]:
            if time.monotonic()-started>=limit-2:state='time_budget_exhausted';break
            ids_list,extra=call_input(call,inputs,allrows,ep['close_id'],ep['forced_suffix'],ep['newlines'],ep['sampling']['eos_token_id'])
            if len(ids_list)+call['max_new_tokens']>ep['context_tokens']:raise ValueError('context_overflow')
            save(REC/'active-call.json',{**call,'input_tokens':len(ids_list),'input_ids_sha256':digest(ids_list),'started_utc':utc()})
            ids=torch.tensor([ids_list],device='cuda');mask=torch.ones_like(ids)
            torch.manual_seed(call['seed']);torch.cuda.manual_seed_all(call['seed']);torch.cuda.reset_peak_memory_stats()
            tick=time.monotonic();soft=min(300,limit-(tick-started)-2)
            class Stop(StoppingCriteria):
                deadline=False
                def __call__(self,input_ids,scores,**kwargs):
                    self.deadline=time.monotonic()-tick>=soft
                    return self.deadline or (call['stage']=='reserved_reason' and int(input_ids[0,-1])==ep['close_id'])
            stop=Stop();call_timer=threading.Timer(min(soft+15,limit-(tick-started)),hard,args=('CallHardDeadline',));call_timer.daemon=True;call_timer.start()
            with torch.inference_mode():
                output=model.model.generate(input_ids=ids,attention_mask=mask,max_new_tokens=call['max_new_tokens'],stopping_criteria=StoppingCriteriaList([stop]),return_dict_in_generate=False,output_scores=False,output_logits=False,**ep['sampling'])
            torch.cuda.synchronize();out=output[0,len(ids_list):].tolist();elapsed=time.monotonic()-tick
            call_timer.cancel();call_timer=None
            row={**call,'model':base.parent.CFG['model'],'input_tokens':len(ids_list),'input_ids_sha256':digest(ids_list),'input_adaptation':extra,
                 'output_ids':out,'output_tokens':len(out),'raw_output':model.tokenizer.decode(out,skip_special_tokens=False),
                 'wall_seconds':elapsed,'peak_vram_bytes':int(torch.cuda.max_memory_allocated()),'soft_time_limit_reached':stop.deadline,
                 'cap_hit':len(out)==call['max_new_tokens'],'eos_seen':bool(out and out[-1] in ep['sampling']['eos_token_id'])}
            verify_rows(ep,inputs,allrows+[row]);append(REC/'generations.jsonl',row);allrows.append(row);(REC/'active-call.json').unlink()
            save(REC/'progress.json',{'status':'running','recorded_calls':len(allrows),'planned_recorded_calls':126,'interrupted_calls':1,'output_tokens':sum(r['output_tokens'] for r in allrows),'recovery_session_seconds':time.monotonic()-started,'absolute_deadline_utc':review['absolute_deadline_utc']})
            print(len(allrows),call['task_id'],call['stage'],len(out),flush=True);del output,ids,mask
        else:state='complete_with_interruption'
        finished=utc();timer.cancel()
        selected=decisions(ep,inputs,cached,allrows,lambda x:model.tokenizer.decode(x,skip_special_tokens=False))
        with (OUT/'combined-generations.jsonl').open('xb') as f:
            for row in allrows:f.write((json.dumps(row,ensure_ascii=False)+'\n').encode())
            f.flush();os.fsync(f.fileno())
        save(OUT/'selected-decisions.json',selected)
        files={'plan.json':'plan_sha256','combined-generations.jsonl':'generation_sha256','cached-generations.json':'cache_sha256','selected-decisions.json':'decisions_sha256','recovery-01/effective-plan.json':'effective_plan_sha256','recovery-01/recovery-review.json':'recovery_review_sha256'}
        seal={key:sha(OUT/file) for file,key in files.items()}
        seal.update(status=state,time_utc=utc(),generation_path='combined-generations.jsonl',effective_plan_path='recovery-01/effective-plan.json',recovery_review_path='recovery-01/recovery-review.json',new_calls=len(allrows),new_output_tokens=sum(r['output_tokens'] for r in allrows),interrupted_calls=1,unrecorded_output_token_bounds=[0,1024],hidden_labels_read_by_generation=False)
        # Replay twice against saved records to bind actual persisted selection bytes.
        replay=decisions(ep,inputs,cached,rows(OUT/'combined-generations.jsonl'),lambda x:model.tokenizer.decode(x,skip_special_tokens=False))
        if replay!=read(OUT/'selected-decisions.json'):raise ValueError('selection_replay_failed')
        save(OUT/'selection-audit.json',{'passed':True,'rows':len(allrows),'decisions':144,'bindings':{rel(OUT/f):sha(OUT/f) for f in files},'method':'Pinned local tokenizer replay; no program execution or hidden labels'})
        save(OUT/'decision-freeze.json',seal);save(REC/'progress.json',seal)
    except BaseException as e:
        save(REC/'failure.json',{'type':type(e).__name__,'time_utc':utc(),'wall_seconds':time.monotonic()-started,'retry':'No automatic retry'});raise
    finally:
        if call_timer:call_timer.cancel()
        timer.cancel()
        append(REC/'sessions.jsonl',{'status':state,'wall_seconds':time.monotonic()-started,'pid':os.getpid(),'generation_finished_utc':finished,'ended_utc':utc()})
        (REC/'session-active.json').unlink();(REC/'execution.lock').unlink()
    print(json.dumps({'audit_seal_passed':bool(audit_seal()),'status':state}),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('operation',choices=['generate','verify','audit']);a=ap.parse_args()
    if a.operation=='generate':generate()
    elif a.operation=='verify':verify_recovery();print('Recovery overlay verified; no generation')
    else:print(json.dumps({'passed':bool(audit_seal())}))
