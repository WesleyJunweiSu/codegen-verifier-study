"""Fixed development preparation/local generation only. No task execution or scoring."""
import argparse
from datetime import datetime,timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from verifier_study.bigcode_budget import digest,arm_order,public_prelude,extract_and_gate,next_call,validate_rows,selections
CONFIG=ROOT/'configs/bigcode-budget-development.json'
CFG=json.loads(CONFIG.read_text())
OUT=ROOT/'runs'/CFG['run_id']

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()

def save(path,value):
    encoded=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('wb') as f:f.write(encoded);f.flush();os.fsync(f.fileno())
    tmp.replace(path)

def freeze(path,value):
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8'))!=value:raise ValueError('refuse_overwrite_frozen_file')
    else:save(path,value)

def append(path,value):
    with path.open('ab') as f:f.write((json.dumps(value,ensure_ascii=False)+'\n').encode());f.flush();os.fsync(f.fileno())

def rows(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s] if path.exists() else []

def utc():return datetime.now(timezone.utc).isoformat()

def git(*args):
    return subprocess.check_output(['git','-c','safe.directory='+ROOT.as_posix(),*args],cwd=ROOT,text=True).strip()

def fingerprints():
    model=Path(CFG['model_path'])
    info=json.loads((ROOT/CFG['fingerprint']).read_text())
    for f in info['files']:
        path=model/f['file']
        if path.stat().st_size!=f['bytes'] or sha(path)!=f['sha256']:raise ValueError('model_fingerprint_mismatch')
    return info

def packages():return {n:importlib.metadata.version(n) for n in CFG['packages']}

def prepare():
    if (OUT/'plan.json').exists():raise ValueError('prepared_plan_exists_use_verify')
    started=time.monotonic()
    assert packages()==CFG['packages']
    fingerprints()
    from confirmation import load_config
    load_config() # Old immutable sources only, never labels.
    enrollment_path=ROOT/CFG['enrollment'];public_path=ROOT/CFG['public_cache']
    assert sha(enrollment_path)==CFG['enrollment_sha256'] and sha(public_path)==CFG['public_cache_sha256']
    enrollment=json.loads(enrollment_path.read_text());ids=enrollment['development_ids']
    assert len(ids)==CFG['task_count']==len(set(ids)) and not set(ids)&set(enrollment['final_ids'])
    public=rows(public_path)
    assert len(public)==len(ids) and {r['task_id'] for r in public}==set(ids)
    fields={'task_id','libs','complete_prompt','code_prompt','entry_point'}
    assert all(set(r)==fields for r in public)
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(CFG['model_path'],local_files_only=True)
    byid={r['task_id']:r for r in public};inputs=[];lengths=[]
    for tid in ids:
        t=byid[tid];prefix=public_prelude(t['code_prompt'],t['entry_point'])
        messages=[{'role':'system','content':CFG['system_prompt']},{'role':'user','content':CFG['user_prefix']+t['complete_prompt']}]
        for arm in arm_order(CFG,tid):
            rendered=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=arm=='reasoning')
            suffix='<|im_start|>assistant\n' if arm=='reasoning' else '<|im_start|>assistant\n<think>\n\n</think>\n\n'
            assert rendered.endswith(suffix),'unexpected_thinking_template'
            input_ids=tok.encode(rendered,add_special_tokens=False)
            assert tok.decode(input_ids,skip_special_tokens=False)==rendered,'tokenization_roundtrip'
            assert len(input_ids)+CFG['limits']['output_per_task_arm']<=CFG['limits']['context_tokens'],'no_prompt_truncation_allowed'
            item={'task_id':tid,'arm':arm,'entry_point':t['entry_point'],'prelude':prefix,'input_ids':input_ids,'input_ids_sha256':digest(input_ids),'public_record_sha256':digest(t),'rendered_prompt_sha256':hashlib.sha256(rendered.encode()).hexdigest()}
            inputs.append(item);lengths.append({'task_id':tid,'arm':arm,'input_tokens':len(input_ids),'prelude_chars':len(prefix),'input_ids_sha256':item['input_ids_sha256']})
    sources=['configs/bigcode-budget-development.json','scripts/bigcode_budget.py','src/verifier_study/bigcode_budget.py','tests/test_bigcode_budget.py','src/verifier_study/generation.py',CFG['enrollment'],CFG['fingerprint'],'configs/bigcode-assets.json','docker/bigcode-assets/Dockerfile','scripts/bigcode_asset_build.py','docker/bigcode-libraries/Dockerfile','docker/bigcode-libraries/requirements.txt','docker/bigcode-libraries/constraints.txt','vendor/bigcodebench/SOURCE.json','vendor/bigcodebench/bigcodebench/eval/__init__.py','vendor/bigcodebench/bigcodebench/eval/utils.py']
    freeze(OUT/'inputs.json',inputs)
    freeze(OUT/'plan.json',{'schema_version':1,'config':CFG,'task_ids':ids,'input_count':len(inputs),'inputs_sha256':sha(OUT/'inputs.json'),'python':platform.python_version(),'packages':packages(),'source_sha256':{s:sha(ROOT/s) for s in sources},'length_audit':lengths,'preparation_seconds':time.monotonic()-started,'model_weight_hashes_verified':True,'protected_data_read':False,'generation_calls':0,'scorer_implementation_status':'pending isolated implementation/verification before any hidden score'})
    print(json.dumps({'prepared_inputs':len(inputs),'tasks':len(ids),'min_input_tokens':min(x['input_tokens'] for x in lengths),'max_input_tokens':max(x['input_tokens'] for x in lengths),'generation_calls':0,'prepare_seconds':time.monotonic()-started}),flush=True)

def verified(require_committed=False):
    plan=json.loads((OUT/'plan.json').read_text(encoding='utf-8'))
    for p,h in plan['source_sha256'].items():
        if sha(ROOT/p)!=h:raise ValueError('source_hash_mismatch:'+p)
    assert plan['config']==CFG and sha(OUT/'inputs.json')==plan['inputs_sha256']
    assert packages()==plan['packages'] and platform.python_version()==plan['python']
    inputs=json.loads((OUT/'inputs.json').read_text(encoding='utf-8'))
    assert len(inputs)==96 and all(digest(i['input_ids'])==i['input_ids_sha256'] for i in inputs)
    if require_committed:
        for name in list(plan['source_sha256'])+[str((OUT/'plan.json').relative_to(ROOT)).replace('\\','/'),str((OUT/'inputs.json').relative_to(ROOT)).replace('\\','/')]:
            b=subprocess.check_output(['git','-c','safe.directory='+ROOT.as_posix(),'show','HEAD:'+name],cwd=ROOT)
            if hashlib.sha256(b).hexdigest()!=sha(ROOT/name):raise ValueError('freeze_not_committed:'+name)
        review=json.loads((OUT/'method-review.json').read_text())
        assert review['generation_ready'] is True and review['plan_sha256']==sha(OUT/'plan.json')
    return plan,inputs

def generate():
    plan,inputs=verified(require_committed=True)
    old=rows(OUT/'generations.jsonl');validate_rows(CFG,plan['task_ids'],old)
    if (OUT/'decision-freeze.json').exists():
        sealed=json.loads((OUT/'decision-freeze.json').read_text())
        assert sha(OUT/'selected-decisions.json')==sealed['decisions_sha256']
        assert (sha(OUT/'generations.jsonl') if (OUT/'generations.jsonl').exists() else None)==sealed['generation_sha256']
        print('Sealed generation batch; no additional calls');return
    # Any ambiguous crash is an explicit recovery review, never a free retry.
    for name in ['active-call.json','session-active.json','failure.json','execution.lock']:
        if (OUT/name).exists():raise ValueError('recovery_required:'+name)
    if next_call(CFG,plan['task_ids'],old) is None:
        freeze(OUT/'selected-decisions.json',selections(CFG,plan['task_ids'],old));print('Already complete');return
    free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()[0])
    append(OUT/'resource-checks.jsonl',{'time_utc':utc(),'pid':os.getpid(),'free_mib':free,'guard_mib':CFG['limits']['gpu_minimum_free_mib'],'completed_calls':len(old)})
    if free<CFG['limits']['gpu_minimum_free_mib']:
        save(OUT/'progress.json',{'status':'deferred_insufficient_vram','free_mib':free,'model_calls':len(old),'guard_mib':9216});print('Deferred: GPU memory guard');return
    previous=rows(OUT/'sessions.jsonl');spent=sum(s['wall_seconds'] for s in previous)
    remaining=CFG['limits']['cumulative_session_seconds']-spent
    if remaining<=0:print('Cumulative session budget exhausted');return
    lock=OUT/'execution.lock'
    with lock.open('x') as f:f.write(str(os.getpid()))
    started=time.monotonic();session_id=len(previous);pid=os.getpid()
    save(OUT/'session-active.json',{'session_id':session_id,'pid':pid,'started_utc':utc(),'remaining_seconds':remaining,'source_commit':git('rev-parse','HEAD')})
    timer=None;call_timer=None
    def hard_stop(kind):
        save(OUT/'failure.json',{'type':kind,'pid':pid,'time_utc':utc(),'session_wall_seconds':time.monotonic()-started,'interrupted_output_token_cost':'unknown; active-call max_new_tokens is upper bound, no automatic retry'})
        os._exit(124)
    timer=threading.Timer(remaining,hard_stop,args=('CumulativeHardDeadline',));timer.daemon=True;timer.start()
    state='failed';active=None
    try:
        fingerprints()
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        from verifier_study.generation import LocalCausalLM
        from transformers import StoppingCriteria,StoppingCriteriaList
        model=LocalCausalLM(CFG['model_path'],CFG['model']);torch=model.torch
        bykey={(i['task_id'],i['arm']):i for i in inputs}
        while time.monotonic()-started < remaining-2:
            call=next_call(CFG,plan['task_ids'],old)
            if call is None:state='complete';break
            inp=bykey[(call['task_id'],call['arm'])]
            active={**call,'started_utc':utc(),'input_tokens':len(inp['input_ids']),'input_ids_sha256':inp['input_ids_sha256']}
            save(OUT/'active-call.json',active)
            ids=torch.tensor([inp['input_ids']],device='cuda');mask=torch.ones_like(ids)
            torch.manual_seed(call['seed']);torch.cuda.manual_seed_all(call['seed']);torch.cuda.reset_peak_memory_stats()
            tick=time.monotonic();soft=min(CFG['limits']['soft_call_seconds'],remaining-(tick-started)-2)
            class Deadline(StoppingCriteria):
                reached=False
                def __call__(self,input_ids,scores,**kwargs):
                    self.reached=time.monotonic()-tick>=soft
                    return self.reached
            stop=Deadline()
            call_timer=threading.Timer(min(soft+CFG['limits']['call_hard_grace_seconds'],remaining-(tick-started)),hard_stop,args=('CallHardDeadline',));call_timer.daemon=True;call_timer.start()
            with torch.inference_mode():
                output=model.model.generate(input_ids=ids,attention_mask=mask,max_new_tokens=call['max_new_tokens'],stopping_criteria=StoppingCriteriaList([stop]),return_dict_in_generate=False,output_scores=False,output_logits=False,**CFG['sampling'])
            torch.cuda.synchronize();elapsed=time.monotonic()-tick;output_ids=output[0,len(inp['input_ids']):].tolist()
            call_timer.cancel();call_timer=None
            if not 1<=len(output_ids)<=call['max_new_tokens']:raise ValueError('unexpected_output_length')
            raw=model.tokenizer.decode(output_ids,skip_special_tokens=False)
            record={**call,'model':CFG['model'],'input_ids_sha256':inp['input_ids_sha256'],'input_tokens':len(inp['input_ids']),'output_ids':output_ids,'output_tokens':len(output_ids),'raw_output':raw,'wall_seconds':elapsed,'peak_vram_bytes':int(torch.cuda.max_memory_allocated()),'soft_time_limit_reached':stop.reached,'cap_hit':len(output_ids)==call['max_new_tokens'],'eos_seen':output_ids[-1] in CFG['sampling']['eos_token_id'],'selection':extract_and_gate(raw,call['arm'],inp['prelude'],inp['entry_point']),'session_id':session_id,'mean_token_entropy':None}
            append(OUT/'generations.jsonl',record);old.append(record);(OUT/'active-call.json').unlink();active=None
            save(OUT/'progress.json',{'status':'running','calls':len(old),'output_tokens':sum(r['output_tokens'] for r in old),'session_seconds':time.monotonic()-started,'prior_session_seconds':spent})
            print(f"{len(old)} {call['task_id']} {call['arm']} {call['call_index']} tokens={len(output_ids)}",flush=True)
            del output,ids,mask
        else:state='time_budget_exhausted'
        validate_rows(CFG,plan['task_ids'],old)
        freeze(OUT/'selected-decisions.json',selections(CFG,plan['task_ids'],old))
        save(OUT/'decision-freeze.json',{'time_utc':utc(),'status':state,'generation_sha256':sha(OUT/'generations.jsonl') if (OUT/'generations.jsonl').exists() else None,'decisions_sha256':sha(OUT/'selected-decisions.json'),'plan_sha256':sha(OUT/'plan.json'),'model_calls':len(old),'output_tokens':sum(r['output_tokens'] for r in old),'remaining_calls_exist':next_call(CFG,plan['task_ids'],old) is not None,'hidden_labels_read':False})
        save(OUT/'progress.json',{'status':state,'model_calls':len(old),'output_tokens':sum(r['output_tokens'] for r in old)})
    except BaseException as e:
        save(OUT/'failure.json',{'type':type(e).__name__,'time_utc':utc(),'active_call':active,'session_wall_seconds':time.monotonic()-started,'retry':'No automatic retry; inspect active journal and costs first'})
        raise
    finally:
        if call_timer:call_timer.cancel()
        if timer:timer.cancel()
        append(OUT/'sessions.jsonl',{'session_id':session_id,'wall_seconds':time.monotonic()-started,'status':state,'pid':pid})
        (OUT/'session-active.json').unlink();lock.unlink()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('operation',choices=['prepare','verify','generate']);args=parser.parse_args()
    if args.operation=='prepare':
        start=time.monotonic()
        try:prepare()
        except Exception as exc:
            append(OUT/'preparation-failures.jsonl',{'time_utc':utc(),'error_type':type(exc).__name__,'wall_seconds':time.monotonic()-start,'model_calls':0})
            raise
    elif args.operation=='verify':
        p,_=verified();print(json.dumps({'verified_tasks':len(p['task_ids']),'inputs':p['input_count'],'generation_calls_started':0}))
    else:generate()
