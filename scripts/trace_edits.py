"""Two-seed local semantic edits on exposed tasks; host never runs generated code."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from verifier_study.io import read_jsonl,write_json,write_jsonl,append_jsonl,sha256
from verifier_study.generation import build_prompt,extract_code,parses_as_python
from verifier_study.trace_replay import source_trace,input_digest,validate_rows
from verifier_study.trace_edits import ARMS,edited_trace,seed_for,index_for,clustered_contrast
from verifier_study.frozen_decisions import validate_decisions
from generate_matched_budget import freeze

CONFIG=ROOT/'configs/trace-edits-development.json'
CFG=json.loads(CONFIG.read_text())
OUT=ROOT/'runs'/CFG['run_id'];PARENT=ROOT/'runs'/CFG['parent_run'];SOURCE=ROOT/'runs'/CFG['source_run']
MODEL=Path('C:/Users/Asuka/Documents/techblog/models/Qwen3-4B')


def prepare():
    from transformers import AutoTokenizer
    import trace_replay as parent_code
    from confirmation import load_config
    load_config();parent_plan,parent_inputs=parent_code.verified()
    annotations=json.loads((OUT/'proposed-edits.json').read_text(encoding='utf-8'))
    review=json.loads((OUT/'edit-review.json').read_text(encoding='utf-8'))
    assert review['approved'] and review['annotations_sha256']==sha256(OUT/'proposed-edits.json')
    assert all(r['approved'] for r in review['per_task'])
    edits={r['task_id']:r for r in annotations['annotations']}
    assert set(edits)==set(parent_plan['task_ids'])=={r['task_id'] for r in review['per_task']}
    tasks=[t for t in parent_plan['task_ids'] if edits[t]['eligible']]
    assert len(tasks)==14, 'Resolve any eligibility change before freezing this all14-task batch'
    assert annotations['source_file_sha256']==sha256(SOURCE/'generations.jsonl')
    assert annotations['public_prompt_file_sha256']==sha256(ROOT/'data/prompts/mbpp-v0.2.0.jsonl')
    sources={r['task_id']:r for r in read_jsonl(SOURCE/'generations.jsonl') if r['sample_index']==4}
    prompts={r['task_id']:r['prompt'] for r in read_jsonl(ROOT/'data/prompts/mbpp-v0.2.0.jsonl')}
    old_inputs={r['task_id']:r for r in parent_inputs if r['arm']=='observed_trace'}
    old_rows={r['task_id']:r for r in read_jsonl(PARENT/'generations.jsonl') if r['arm']=='observed_trace'}
    packages={n:importlib.metadata.version(n) for n in parent_plan['packages']}
    assert packages==parent_plan['packages']
    tok=AutoTokenizer.from_pretrained(str(MODEL),local_files_only=True)
    for f in json.loads((ROOT/'configs/model-fingerprint.json').read_text())['files']:
        if not f['file'].endswith('.safetensors'): assert sha256(MODEL/f['file'])==f['sha256']
    inputs=[];reused=[];lengths=[]
    for ti,tid in enumerate(tasks):
        e=edits[tid];s=sources[tid];trace=source_trace(s['raw_output'],s['thinking_complete'])
        assert hashlib.sha256(trace.encode()).hexdigest()==e['source_trace_sha256']
        assert e['public_evidence']['exact_quote'] in prompts[tid]
        assert trace.index(e['original'])==e['position']['start']
        rendered=tok.apply_chat_template(build_prompt(prompts[tid]),tokenize=False,add_generation_prompt=True,enable_thinking=True)
        assert rendered.endswith('<|im_start|>assistant\n')
        prefix=tok.encode(rendered+'<think>\n',add_special_tokens=False)
        suffix=parent_plan['suffix_ids'];lens={}
        for replicate in (0,1):
            for arm in ARMS[ti%3:]+ARMS[:ti%3]:
                text=edited_trace(trace,e,arm);ids=tok.encode(text,add_special_tokens=False)
                assert tok.decode(ids,skip_special_tokens=False)==text
                lens[arm]=len(ids)
                p=dict(task_id=tid,sample_index=index_for(arm,replicate),arm=arm,replicate=replicate,seed=seed_for(tid,replicate),
                       source_complete=s['thinking_complete'],trace_tokens=len(ids),input_ids=prefix+ids+suffix)
                if replicate==0 and arm=='original':
                    old=old_rows[tid]
                    assert p['input_ids']==old_inputs[tid]['input_ids'] and p['seed']==old['seed']
                    assert old['input_ids_sha256']==input_digest(p['input_ids'])
                    for setting in ['answer_cap','temperature','top_p','top_k']: assert CFG[setting]==parent_plan['config'][setting]
                    r={**old,**{k:v for k,v in p.items() if k!='input_ids'},'reused_from':dict(run=CFG['parent_run'],sample_index=10)}
                    validate_rows([r],[p],512);reused.append(r)
                else: inputs.append(p)
        lengths.append(dict(task_id=tid,source_complete=s['thinking_complete'],trace_tokens=lens,
                            edit_tokens={a:len(tok.encode(e[a],add_special_tokens=False)) for a in ARMS}))
    assert len(inputs)==CFG['max_calls']==70 and len(reused)==14
    paths=[CONFIG,Path(__file__),OUT/'proposed-edits.json',OUT/'edit-review.json',
           ROOT/'src/verifier_study/trace_edits.py',ROOT/'src/verifier_study/trace_replay.py',ROOT/'src/verifier_study/generation.py',
           ROOT/'src/verifier_study/io.py',ROOT/'scripts/generate_matched_budget.py',ROOT/'scripts/trace_replay.py',
           ROOT/'src/verifier_study/frozen_decisions.py',ROOT/'scripts/evaluate_linux.py',ROOT/'docker/Dockerfile.eval',
           ROOT/'.github/workflows/score-trace-edits.yml',ROOT/'configs/model-fingerprint.json',ROOT/'configs/split-manifest-v2.json',
           ROOT/'data/prompts/mbpp-v0.2.0.jsonl',SOURCE/'generations.jsonl',PARENT/'plan.json',PARENT/'inputs.json',
           PARENT/'generations.jsonl',PARENT/'score-plan.json',PARENT/'linux/evaluation.jsonl',PARENT/'linux/metadata.json']
    freeze(OUT/'inputs.json',inputs);freeze(OUT/'reused-generations.json',reused)
    freeze(OUT/'plan.json',dict(config=CFG,task_ids=tasks,packages=packages,dataset_sha256=parent_plan['dataset_sha256'],
        source_strata=parent_plan['source_strata'],length_audit=lengths,inputs_digest=input_digest(inputs),
        reused_sha256=sha256(OUT/'reused-generations.json'),source_hashes={p.relative_to(ROOT).as_posix():sha256(p) for p in paths},
        annotation_review='Separate agent review with historical outcome exposure; neither blinded nor independent human validation.'))
    print('Frozen70 new inputs,14 verified cached anchors,14 independent tasks',flush=True)


def verified():
    p=json.loads((OUT/'plan.json').read_text());inputs=json.loads((OUT/'inputs.json').read_text())
    for path,digest in p['source_hashes'].items(): assert sha256(ROOT/path)==digest,path
    assert input_digest(inputs)==p['inputs_digest'] and len(inputs)==70
    assert sha256(OUT/'reused-generations.json')==p['reused_sha256']
    return p,inputs


def generate():
    plan,inputs=verified()
    assert {n:importlib.metadata.version(n) for n in plan['packages']}==plan['packages']
    path=OUT/'new-generations.jsonl';rows=read_jsonl(path) if path.exists() else []
    validate_rows(rows,inputs,CFG['answer_cap']);done={(r['task_id'],r['sample_index']) for r in rows}
    if len(done)==len(inputs):return
    assert not (OUT/'failures.jsonl').exists() and not (OUT/'active-call.json').exists(), 'Recovery review required; no unrecorded free retries'
    free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()[0])
    append_jsonl(OUT/'attempts.jsonl',dict(time=time.time(),pid=os.getpid(),free_mib=free,completed_calls=len(rows)))
    if free<CFG['gpu_minimum_free_mib']:
        write_json(OUT/'progress.json',dict(status='deferred_insufficient_vram',free_mib=free));return
    lock=OUT/'execution.lock'
    with lock.open('x') as f:f.write(str(os.getpid()))
    started=time.time()
    def deadline():
        try:append_jsonl(OUT/'failures.jsonl',dict(time=time.time(),type='HardDeadline',partial_cost='Unknown interrupted call is not free; active-call.json'))
        finally:os._exit(124)
    timer=threading.Timer(CFG['max_wall_seconds'],deadline);timer.daemon=True;timer.start()
    write_json(OUT/'execution.json',dict(pid=os.getpid(),started=started,deadline=started+CFG['max_wall_seconds'],interpreter=sys.executable))
    try:
        for f in json.loads((ROOT/'configs/model-fingerprint.json').read_text())['files']:assert sha256(MODEL/f['file'])==f['sha256']
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        from verifier_study.generation import LocalCausalLM
        model=LocalCausalLM(MODEL,'Qwen/Qwen3-4B');torch=model.torch
        for p in inputs:
            if (p['task_id'],p['sample_index']) in done:continue
            write_json(OUT/'active-call.json',dict(task_id=p['task_id'],arm=p['arm'],replicate=p['replicate'],start=time.time(),input_tokens=len(p['input_ids'])))
            ids=torch.tensor([p['input_ids']],device='cuda');mask=torch.ones_like(ids)
            torch.manual_seed(p['seed']);torch.cuda.manual_seed_all(p['seed']);torch.cuda.reset_peak_memory_stats();tick=time.perf_counter()
            with torch.inference_mode():
                result=model.model.generate(input_ids=ids,attention_mask=mask,do_sample=True,temperature=CFG['temperature'],top_p=CFG['top_p'],
                    top_k=CFG['top_k'],max_new_tokens=CFG['answer_cap'],return_dict_in_generate=False,output_scores=False,output_logits=False,
                    pad_token_id=model.tokenizer.eos_token_id)
            torch.cuda.synchronize();elapsed=time.perf_counter()-tick;output_ids=result[0,len(p['input_ids']):].tolist()
            code=extract_code(model.tokenizer.decode(output_ids,skip_special_tokens=True))
            r={k:v for k,v in p.items() if k!='input_ids'}
            r.update(generation_kind='trace_edit_'+p['arm'],model_id='Qwen/Qwen3-4B',input_ids_sha256=input_digest(p['input_ids']),
                raw_output=model.tokenizer.decode(output_ids,skip_special_tokens=False),output_ids=output_ids,code=code,
                code_parses=bool(code) and parses_as_python(code),input_tokens=len(p['input_ids']),output_tokens=len(output_ids),
                wall_seconds=elapsed,peak_vram_bytes=int(torch.cuda.max_memory_allocated()),cap_hit=len(output_ids)==512,mean_token_entropy=None)
            append_jsonl(path,r);rows.append(r);(OUT/'active-call.json').unlink()
            write_json(OUT/'progress.json',dict(status='running',calls=len(rows),output_tokens=sum(x['output_tokens'] for x in rows)))
            print(f"{len(rows)}/70 {p['task_id']} r{p['replicate']} {p['arm']} {len(output_ids)}tokens",flush=True)
        validate_rows(rows,inputs,512);assert len(rows)==70 and sum(r['output_tokens'] for r in rows)<=CFG['max_output_tokens']
        write_json(OUT/'progress.json',dict(status='generation_complete',calls=70,output_tokens=sum(r['output_tokens'] for r in rows),generation_wall_seconds=time.time()-started))
    except BaseException as e:
        append_jsonl(OUT/'failures.jsonl',dict(time=time.time(),type=type(e).__name__,message=str(e),partial_cost='Active call, if any, has unknown unrecorded output cost'))
        raise
    finally:timer.cancel();lock.unlink()


def freeze_score():
    plan,inputs=verified();rows=read_jsonl(OUT/'new-generations.jsonl');validate_rows(rows,inputs,512);assert len(rows)==70
    decisions=[dict(task_id=p['task_id'],method=f"r{p['replicate']}_{p['arm']}",sample_index=p['sample_index'],accepted=True) for p in inputs]
    write_jsonl(OUT/'generations.jsonl',rows);write_jsonl(OUT/'frozen-decisions.jsonl',decisions)
    score=dict(schema_version=1,task_ids=plan['task_ids'],methods=sorted({r['method'] for r in decisions}),dataset_sha256=plan['dataset_sha256'],
        generations_sha256=sha256(OUT/'generations.jsonl'),decisions_sha256=sha256(OUT/'frozen-decisions.jsonl'),
        plan_sha256=sha256(OUT/'plan.json'),inputs_sha256=sha256(OUT/'inputs.json'),decision_order='Fixed arm/replicate keys; no selection.14 old anchors reused after verification, not rescored.')
    validate_decisions(score,rows,decisions);freeze(OUT/'score-plan.json',score)


def analyze():
    plan,inputs=verified();score=json.loads((OUT/'score-plan.json').read_text());meta=json.loads((OUT/'linux/metadata.json').read_text())
    for key,name in [('generations_sha256','generations.jsonl'),('decisions_sha256','frozen-decisions.jsonl'),('plan_sha256','plan.json'),('inputs_sha256','inputs.json')]:
        assert score[key]==sha256(OUT/name),name
    for key in ['generations_sha256','decisions_sha256','dataset_sha256']:assert score[key]==meta[key]
    assert meta['score_plan_sha256']==sha256(OUT/'score-plan.json')
    assert (OUT/'linux/decisions.jsonl').read_bytes()==(OUT/'frozen-decisions.jsonl').read_bytes()
    rows=read_jsonl(OUT/'generations.jsonl');validate_rows(rows,inputs,512)
    labels={(r['task_id'],r['sample_index']):r for r in read_jsonl(OUT/'linux/evaluation.jsonl')};assert len(labels)==len(rows)==70
    reused=json.loads((OUT/'reused-generations.json').read_text());old={(r['task_id'],r['sample_index']):r for r in read_jsonl(PARENT/'linux/evaluation.jsonl')}
    for r in reused:labels[r['task_id'],r['sample_index']]=old[r['task_id'],10]
    all_rows=rows+reused;assert len(all_rows)==84 and len(labels)==84
    for r in all_rows:assert labels[r['task_id'],r['sample_index']]['code_sha256']==hashlib.sha256(r['code'].encode()).hexdigest()
    lookup={(r['task_id'],r['sample_index']):r for r in all_rows};tasks=[]
    for t in plan['source_strata']:
        tid=t['task_id'];tasks.append({**t,'replicates':{str(s):{a:labels[tid,index_for(a,s)]['pass'] for a in ARMS} for s in (0,1)},
            'code_changed_vs_original':{str(s):{a:lookup[tid,index_for(a,s)]['code']!=lookup[tid,index_for('original',s)]['code'] for a in ARMS[1:]} for s in (0,1)}})
    contrasts={f'{l}_minus_{r}':clustered_contrast(tasks,l,r) for l,r in [('paraphrase','error'),('original','paraphrase'),('original','error')]}
    by_seed={str(s):dict(correct={a:sum(t['replicates'][str(s)][a] for t in tasks) for a in ARMS},
        contrasts={f'{l}_minus_{r}':dict(wins=[t['task_id'] for t in tasks if t['replicates'][str(s)][l] and not t['replicates'][str(s)][r]],
             losses=[t['task_id'] for t in tasks if not t['replicates'][str(s)][l] and t['replicates'][str(s)][r]])
             for l,r in [('paraphrase','error'),('original','paraphrase'),('original','error')]}) for s in (0,1)}
    def cost(group):return dict(calls=len(group),input_tokens=sum(r['input_tokens'] for r in group),output_tokens=sum(r['output_tokens'] for r in group),
        model_seconds=sum(r['wall_seconds'] for r in group),parseable=sum(r['code_parses'] for r in group),cap_hits=sum(r['cap_hit'] for r in group),
        peak_vram_bytes=max(r['peak_vram_bytes'] for r in group))
    summary=dict(independent_tasks=14,replicates_per_task=2,new_calls=70,reused_calls=14,by_seed=by_seed,
        correct_total_out_of28={a:sum(t['replicates'][str(s)][a] for t in tasks for s in (0,1)) for a in ARMS},contrasts=contrasts,
        costs=dict(new=cost(rows),reused_replay_anchors=cost(reused),new_by_arm={a:cost([r for r in rows if r['arm']==a]) for a in ARMS}),
        source_trace_cost='Additional shared historical source generation:18241 output/1446 input tokens,1035.10 model seconds; not free.',
        error_signature_status='Expected signatures saved prospectively; no propagation detector was frozen. Correctness change alone does not establish adopting the injected fact.',
        limitation=CFG['limitations'],uncertainty='Task-cluster bootstrap is exploratory; a degenerate interval is not equivalence. No confirmatory p-value.')
    write_json(OUT/'task-results.json',tasks);write_json(OUT/'summary.json',summary);print(json.dumps(summary,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','generate','freeze','analyze']);a=p.parse_args()
    {'prepare':prepare,'generate':generate,'freeze':freeze_score,'analyze':analyze}[a.stage]()
