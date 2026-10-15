"""Bounded local answer-budget intervention. Never execute task programs."""
import argparse,hashlib,json,os,platform,subprocess,sys,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import bigcode_budget as parent
from verifier_study.bigcode_budget import digest
from verifier_study.answer_budget import schedule,call_input,verify_rows,decisions
from verifier_study.bigcode_scoring import verify_generation
CFG_PATH=ROOT/'configs/answer-budget-development.json'
CFG=json.loads(CFG_PATH.read_text());OUT=ROOT/'runs'/CFG['run_id']
sha=parent.sha;save=parent.save;append=parent.append;read_rows=parent.rows
def read(p):return json.loads(p.read_text(encoding='utf-8'))

def prepare():
    if (OUT/'plan.json').exists():raise ValueError('plan_exists')
    tick=time.monotonic();v=verify_generation(ROOT,parent.OUT);p,ins=parent.verified(require_committed=True)
    parent.fingerprints()
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(parent.CFG['model_path'],local_files_only=True)
    close=tok.encode('</think>',add_special_tokens=False);assert len(close)==1
    suffix=tok.encode('</think>\n\n',add_special_tokens=False);newlines=tok.encode('\n\n',add_special_tokens=False)
    assert tok.decode(close,skip_special_tokens=False)=='</think>'
    previous=read_rows(parent.OUT/'generations.jsonl')
    cached=[r for r in previous if r['call_index']==0 and not r['soft_time_limit_reached'] and (r['cap_hit'] or r['eos_seen'])]
    excluded=[{'task_id':r['task_id'],'arm':r['arm'],'reason':'wall_censored_or_not_terminal'} for r in previous if r not in cached]
    calls=schedule(p['task_ids'],cached,parent.CFG)
    assert len(cached)==65 and len(calls)==127 and sum(c['max_new_tokens'] for c in calls)==323584
    sources=['configs/answer-budget-development.json','scripts/answer_budget.py','src/verifier_study/answer_budget.py','tests/test_answer_budget.py',
        'runs/'+CFG['run_id']+'/experiment-card.md']+list(p['source_sha256'])
    plan={'config':CFG,'task_ids':p['task_ids'],'schedule':calls,'sampling':parent.CFG['sampling'],'close_id':close[0],
        'forced_suffix':suffix,'newlines':newlines,'max_new_output_tokens':sum(c['max_new_tokens'] for c in calls),
        'parent_bindings':v['bindings'],'source_sha256':{s:sha(ROOT/s) for s in sources},
        'python':platform.python_version(),'packages':parent.packages(),'cached_count':len(cached),'excluded_cache':excluded,
        'parent_inputs_sha256':sha(parent.OUT/'inputs.json'),'preparation_seconds':time.monotonic()-tick,
        'context_tokens':parent.CFG['limits']['context_tokens'],'hidden_data_read':False}
    save(OUT/'cached-generations.json',cached);plan['cache_sha256']=sha(OUT/'cached-generations.json')
    save(OUT/'plan.json',plan)
    print(json.dumps({'tasks':48,'cached_calls':len(cached),'new_calls_ceiling':len(calls),'new_output_ceiling':plan['max_new_output_tokens'],'excluded_cache':excluded}))

def verified(committed=False):
    p=read(OUT/'plan.json')
    if p['config']!=CFG or p['python']!=platform.python_version() or p['packages']!=parent.packages():raise ValueError('runtime_or_config_changed')
    bindings={**p['source_sha256'],**p['parent_bindings']}
    bindings[(OUT/'cached-generations.json').relative_to(ROOT).as_posix()]=p['cache_sha256']
    bindings[(OUT/'plan.json').relative_to(ROOT).as_posix()]=sha(OUT/'plan.json')
    for name,h in bindings.items():
        if sha(ROOT/name)!=h:raise ValueError('changed:'+name)
        if committed:
            b=subprocess.check_output(['git','-c','safe.directory='+ROOT.as_posix(),'show','HEAD:'+name],cwd=ROOT)
            if hashlib.sha256(b).hexdigest()!=h:raise ValueError('not_committed:'+name)
    if committed:
        review=read(OUT/'method-review.json')
        if review['plan_sha256']!=sha(OUT/'plan.json') or not review['generation_ready']:raise ValueError('review_required')
    ins={(i['task_id'],i['arm']):i for i in read(parent.OUT/'inputs.json')}
    return p,ins,read(OUT/'cached-generations.json')

def generate():
    p,inputs,cached=verified(True)
    for name in ['session-active.json','failure.json','execution.lock','generations.jsonl','decision-freeze.json','sessions.jsonl']:
        if (OUT/name).exists():raise ValueError('no_automatic_restart:'+name)
    free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()[0])
    append(OUT/'resource-checks.jsonl',{'time_utc':parent.utc(),'free_mib':free,'guard_mib':9216})
    if free<9216:
        save(OUT/'progress.json',{'status':'deferred_insufficient_vram','free_mib':free,'model_calls':0});return
    with (OUT/'execution.lock').open('x') as f:f.write(str(os.getpid()))
    started=time.monotonic();limit=CFG['cumulative_session_seconds'];rows=[];state='failed';timer=None;call_timer=None
    save(OUT/'session-active.json',{'pid':os.getpid(),'started_utc':parent.utc(),'limit_seconds':limit,'source_commit':parent.git('rev-parse','HEAD')})
    def hard(kind):
        save(OUT/'failure.json',{'type':kind,'time_utc':parent.utc(),'wall_seconds':time.monotonic()-started,'interrupted_cost':'Unknown actual tokens, bounded by active-call max_new_tokens; no free retry'});os._exit(124)
    timer=threading.Timer(limit,hard,args=('GlobalHardDeadline',));timer.daemon=True;timer.start()
    try:
        parent.fingerprints();os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        from verifier_study.generation import LocalCausalLM
        from transformers import StoppingCriteria,StoppingCriteriaList
        model=LocalCausalLM(parent.CFG['model_path'],parent.CFG['model']);torch=model.torch
        for call in p['schedule']:
            if time.monotonic()-started>=limit-2:state='time_budget_exhausted';break
            token_ids,extra=call_input(call,inputs,rows,p['close_id'],p['forced_suffix'],p['newlines'],p['sampling']['eos_token_id'])
            if len(token_ids)+call['max_new_tokens']>p['context_tokens']:raise ValueError('context_overflow')
            save(OUT/'active-call.json',{**call,'input_tokens':len(token_ids),'input_ids_sha256':digest(token_ids),'started_utc':parent.utc()})
            ids=torch.tensor([token_ids],device='cuda');mask=torch.ones_like(ids)
            torch.manual_seed(call['seed']);torch.cuda.manual_seed_all(call['seed']);torch.cuda.reset_peak_memory_stats()
            tick=time.monotonic();soft=min(300,limit-(tick-started)-2)
            class Stop(StoppingCriteria):
                deadline=False
                def __call__(self,input_ids,scores,**kwargs):
                    self.deadline=time.monotonic()-tick>=soft
                    return self.deadline or (call['stage']=='reserved_reason' and int(input_ids[0,-1])==p['close_id'])
            stop=Stop();call_timer=threading.Timer(min(soft+15,limit-(tick-started)),hard,args=('CallHardDeadline',));call_timer.daemon=True;call_timer.start()
            with torch.inference_mode():
                output=model.model.generate(input_ids=ids,attention_mask=mask,max_new_tokens=call['max_new_tokens'],stopping_criteria=StoppingCriteriaList([stop]),
                    return_dict_in_generate=False,output_scores=False,output_logits=False,**p['sampling'])
            torch.cuda.synchronize();out=output[0,len(token_ids):].tolist();elapsed=time.monotonic()-tick
            call_timer.cancel();call_timer=None
            row={**call,'model':parent.CFG['model'],'input_tokens':len(token_ids),'input_ids_sha256':digest(token_ids),'input_adaptation':extra,
                'output_ids':out,'output_tokens':len(out),'raw_output':model.tokenizer.decode(out,skip_special_tokens=False),
                'wall_seconds':elapsed,'peak_vram_bytes':int(torch.cuda.max_memory_allocated()),'soft_time_limit_reached':stop.deadline,
                'cap_hit':len(out)==call['max_new_tokens'],'eos_seen':bool(out and out[-1] in p['sampling']['eos_token_id'])}
            verify_rows(p,inputs,rows+[row]);append(OUT/'generations.jsonl',row);rows.append(row);(OUT/'active-call.json').unlink()
            save(OUT/'progress.json',{'status':'running','new_calls':len(rows),'planned_new_calls':len(p['schedule']),'output_tokens':sum(r['output_tokens'] for r in rows),'session_seconds':time.monotonic()-started})
            print(len(rows),call['task_id'],call['stage'],len(out),flush=True);del output,ids,mask
        else:state='complete'
        selected=decisions(p,inputs,cached,rows,lambda x:model.tokenizer.decode(x,skip_special_tokens=False))
        save(OUT/'selected-decisions.json',selected)
        save(OUT/'decision-freeze.json',{'status':state,'time_utc':parent.utc(),'plan_sha256':sha(OUT/'plan.json'),'generation_sha256':sha(OUT/'generations.jsonl') if rows else None,
            'decisions_sha256':sha(OUT/'selected-decisions.json'),'cache_sha256':p['cache_sha256'],'new_calls':len(rows),'new_output_tokens':sum(r['output_tokens'] for r in rows),'hidden_labels_read_by_generation':False})
        save(OUT/'progress.json',{'status':state,'new_calls':len(rows),'new_output_tokens':sum(r['output_tokens'] for r in rows)})
    except BaseException as e:
        save(OUT/'failure.json',{'type':type(e).__name__,'time_utc':parent.utc(),'wall_seconds':time.monotonic()-started,'retry':'No automatic retry'});raise
    finally:
        if call_timer:call_timer.cancel()
        if timer:timer.cancel()
        append(OUT/'sessions.jsonl',{'status':state,'wall_seconds':time.monotonic()-started,'pid':os.getpid()})
        (OUT/'session-active.json').unlink();(OUT/'execution.lock').unlink()

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('operation',choices=['prepare','verify','generate']);args=ap.parse_args()
    if args.operation=='prepare':prepare()
    elif args.operation=='verify':verified();print('Verified frozen answer-budget plan')
    else:generate()
