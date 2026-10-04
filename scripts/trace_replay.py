"""Frozen, bounded answer replay on exposed development; scoring only in Docker."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from verifier_study.io import read_jsonl, write_json, write_jsonl, append_jsonl, sha256
from verifier_study.generation import build_prompt, extract_code, parses_as_python
from verifier_study.trace_replay import ARMS, source_trace, intervention, seed_for, input_digest, validate_rows
from verifier_study.frozen_decisions import validate_decisions
from generate_matched_budget import freeze

CONFIG = ROOT/'configs/trace-replay-development.json'
CFG = json.loads(CONFIG.read_text(encoding='utf-8'))
OUT = ROOT/'runs'/CFG['run_id']
PARENT = ROOT/'runs'/CFG['parent_run']
MODEL = Path('C:/Users/Asuka/Documents/techblog/models/Qwen3-4B')


def prepare():
    from transformers import AutoTokenizer
    from confirmation import load_config
    load_config()
    assert CFG['arms'] == list(ARMS)
    parent = json.loads((PARENT/'budget-plan.json').read_text(encoding='utf-8'))
    dataset_sha = json.loads((PARENT/'score-plan.json').read_text(encoding='utf-8'))['dataset_sha256']
    for path, digest in parent['source_hashes'].items(): assert sha256(ROOT/path) == digest, path
    tasks = [r['task_id'] for r in parent['tasks'] if r['triggered']]
    split = json.loads((ROOT/'configs/split-manifest-v2.json').read_text(encoding='utf-8'))
    assert len(tasks) == 14 and set(tasks) <= set(split['development_primary'])
    rows = [r for r in read_jsonl(PARENT/'generations.jsonl') if r['sample_index'] == 4]
    assert len(rows) == 14 and {r['task_id'] for r in rows} == set(tasks)
    packages = {n:importlib.metadata.version(n) for n in ['torch','transformers','accelerate','tokenizers']}
    assert packages == json.loads((PARENT/'manifest.json').read_text(encoding='utf-8'))['packages']
    for f in json.loads((ROOT/'configs/model-fingerprint.json').read_text())['files']:
        if not f['file'].endswith('.safetensors'): assert sha256(MODEL/f['file']) == f['sha256']
    tok = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    filler = tok.encode('.', add_special_tokens=False)
    assert len(filler) == 1
    suffix = tok.encode('\n</think>\n\n', add_special_tokens=False)
    prompts = {r['task_id']:r['prompt'] for r in read_jsonl(ROOT/'data/prompts/mbpp-v0.2.0.jsonl')}
    sources = {r['task_id']:r for r in rows}
    inputs = []; strata = []
    for ti, tid in enumerate(tasks):
        r = sources[tid]; trace = source_trace(r['raw_output'], r['thinking_complete'])
        ids = tok.encode(trace, add_special_tokens=False)
        assert tok.decode(ids, skip_special_tokens=False) == trace, 'Lossy text reconstruction'
        rendered = tok.apply_chat_template(build_prompt(prompts[tid]), tokenize=False, add_generation_prompt=True, enable_thinking=True)
        assert rendered.endswith('<|im_start|>assistant\n')
        rendered += '<think>\n'
        prefix = tok.encode(rendered, add_special_tokens=False)
        strata.append(dict(task_id=tid, source_complete=r['thinking_complete'], reconstructed_trace_tokens=len(ids), source_output_tokens=r['output_tokens']))
        # Deterministic rotated order balances desktop drift without inspecting outcomes.
        for arm in ARMS[ti%4:] + ARMS[:ti%4]:
            payload = intervention(ids, arm, filler[0])
            inputs.append(dict(task_id=tid, sample_index=10+ARMS.index(arm), arm=arm, seed=seed_for(tid),
                source_complete=r['thinking_complete'], trace_tokens=len(payload), input_ids=prefix+payload+suffix))
    assert sum(r['source_complete'] for r in strata) == 8
    paths = [CONFIG, Path(__file__), ROOT/'src/verifier_study/trace_replay.py', ROOT/'src/verifier_study/generation.py',
             ROOT/'src/verifier_study/frozen_decisions.py', ROOT/'scripts/evaluate_linux.py', ROOT/'scripts/generate_matched_budget.py',
             ROOT/'configs/model-fingerprint.json', ROOT/'configs/split-manifest-v2.json', ROOT/'data/prompts/mbpp-v0.2.0.jsonl',
             ROOT/'docker/Dockerfile.eval', ROOT/'.github/workflows/score-frozen.yml', PARENT/'budget-plan.json', PARENT/'generations.jsonl', PARENT/'score-plan.json']
    OUT.mkdir(exist_ok=True)
    freeze(OUT/'plan.json', dict(config=CFG, task_ids=tasks, source_strata=strata, packages=packages,
         dataset_sha256=dataset_sha, filler_id=filler[0], suffix_ids=suffix, inputs_digest=input_digest(inputs),
         parent_code_commit='b8c5299',
         tokenization='Reconstructed text tokens, not original saved token IDs. Filler IDs passed directly without re-tokenizing.',
         source_hashes={p.relative_to(ROOT).as_posix():sha256(p) for p in paths}))
    freeze(OUT/'inputs.json', inputs)
    print('Prepared56 exact inputs for14 development tasks;8 completed/6 incomplete source traces', flush=True)


def verified():
    plan = json.loads((OUT/'plan.json').read_text(encoding='utf-8'))
    for path, digest in plan['source_hashes'].items(): assert sha256(ROOT/path) == digest, path
    inputs = json.loads((OUT/'inputs.json').read_text(encoding='utf-8'))
    assert input_digest(inputs) == plan['inputs_digest']
    assert len(inputs) == CFG['max_calls']
    return plan, inputs


def generate():
    plan, inputs = verified()
    assert {n:importlib.metadata.version(n) for n in plan['packages']} == plan['packages']
    path = OUT/'new-generations.jsonl'
    rows = read_jsonl(path) if path.exists() else []
    validate_rows(rows, inputs, CFG['answer_cap'])
    done = {(r['task_id'], r['sample_index']) for r in rows}
    if len(done) == CFG['max_calls']: return
    if (OUT/'failures.jsonl').exists(): raise RuntimeError('Prior failure requires explicit recovery decision; no free retry')
    if (OUT/'active-call.json').exists(): raise RuntimeError('Unaccounted interrupted call; inspect before retry')
    free = int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()[0])
    append_jsonl(OUT/'attempts.jsonl',dict(time=time.time(), pid=os.getpid(), free_mib=free, completed_calls=len(rows)))
    if free < CFG['gpu_minimum_free_mib']:
        write_json(OUT/'progress.json',dict(status='deferred_insufficient_vram',free_mib=free)); return
    lock = OUT/'execution.lock'
    with lock.open('x') as f: f.write(str(os.getpid()))
    started = time.time()
    def deadline():
        append_jsonl(OUT/'failures.jsonl', dict(time=time.time(), type='HardDeadline', unrecorded_cost='See active-call.json; partial tokens unknown, not free'))
        os._exit(124)
    timer = threading.Timer(CFG['max_wall_seconds'], deadline); timer.daemon=True; timer.start()
    write_json(OUT/'execution.json',dict(pid=os.getpid(), started=started, deadline=started+CFG['max_wall_seconds'], interpreter=sys.executable))
    try:
        for f in json.loads((ROOT/'configs/model-fingerprint.json').read_text())['files']: assert sha256(MODEL/f['file']) == f['sha256']
        os.environ['HF_HUB_OFFLINE']='1'; os.environ['TRANSFORMERS_OFFLINE']='1'
        from verifier_study.generation import LocalCausalLM
        model = LocalCausalLM(MODEL, 'Qwen/Qwen3-4B'); torch=model.torch
        for p in inputs:
            if (p['task_id'],p['sample_index']) in done: continue
            write_json(OUT/'active-call.json',dict(task_id=p['task_id'],arm=p['arm'],start=time.time(),input_tokens=len(p['input_ids'])))
            ids=torch.tensor([p['input_ids']],device='cuda'); mask=torch.ones_like(ids)
            torch.manual_seed(p['seed']); torch.cuda.manual_seed_all(p['seed']); torch.cuda.reset_peak_memory_stats()
            tick=time.perf_counter()
            with torch.inference_mode():
                result=model.model.generate(input_ids=ids,attention_mask=mask,do_sample=True,
                    temperature=CFG['temperature'],top_p=CFG['top_p'],top_k=CFG['top_k'],max_new_tokens=CFG['answer_cap'],
                    return_dict_in_generate=False,output_scores=False,output_logits=False,pad_token_id=model.tokenizer.eos_token_id)
            torch.cuda.synchronize(); elapsed=time.perf_counter()-tick
            output_ids=result[0,len(p['input_ids']):].tolist()
            raw=model.tokenizer.decode(output_ids,skip_special_tokens=False)
            answer=model.tokenizer.decode(output_ids,skip_special_tokens=True)
            code=extract_code(answer)
            row={k:v for k,v in p.items() if k!='input_ids'}
            row.update(generation_kind='trace_replay_'+p['arm'],model_id='Qwen/Qwen3-4B',input_ids_sha256=input_digest(p['input_ids']),
                raw_output=raw,output_ids=output_ids,code=code,code_parses=bool(code) and parses_as_python(code),
                input_tokens=len(p['input_ids']),output_tokens=len(output_ids),wall_seconds=elapsed,peak_vram_bytes=int(torch.cuda.max_memory_allocated()),
                cap_hit=len(output_ids)==CFG['answer_cap'],mean_token_entropy=None)
            append_jsonl(path,row); rows.append(row); (OUT/'active-call.json').unlink()
            write_json(OUT/'progress.json',dict(status='running',calls=len(rows),output_tokens=sum(r['output_tokens'] for r in rows)))
            print(f"{len(rows)}/56 {p['task_id']} {p['arm']} {len(output_ids)}tokens",flush=True)
        validate_rows(rows,inputs,CFG['answer_cap'])
        assert len(rows)==56 and sum(r['output_tokens'] for r in rows)<=CFG['max_output_tokens']
        write_json(OUT/'progress.json',dict(status='generation_complete',calls=len(rows),output_tokens=sum(r['output_tokens'] for r in rows),generation_wall_seconds=time.time()-started))
    except BaseException as e:
        append_jsonl(OUT/'failures.jsonl',dict(time=time.time(),type=type(e).__name__,message=str(e),partial_cost='Active call if present has unknown unrecorded cost'))
        raise
    finally:
        timer.cancel();lock.unlink()


def freeze_score():
    plan, inputs = verified(); rows=read_jsonl(OUT/'new-generations.jsonl')
    validate_rows(rows,inputs,CFG['answer_cap']); assert len(rows)==56
    decisions=[dict(task_id=p['task_id'],method=p['arm'],sample_index=p['sample_index'],accepted=True) for p in inputs]
    write_jsonl(OUT/'generations.jsonl',rows); write_jsonl(OUT/'frozen-decisions.jsonl',decisions)
    scoring=dict(schema_version=1,task_ids=plan['task_ids'],methods=list(ARMS),dataset_sha256=plan['dataset_sha256'],
        generations_sha256=sha256(OUT/'generations.jsonl'),decisions_sha256=sha256(OUT/'frozen-decisions.jsonl'),
        inputs_sha256=sha256(OUT/'inputs.json'),plan_sha256=sha256(OUT/'plan.json'),decision_order='Fixed arm indices, no candidate selection; frozen before isolated scoring')
    validate_decisions(scoring,rows,decisions); freeze(OUT/'score-plan.json',scoring)


def analyze():
    plan, inputs=verified();rows=read_jsonl(OUT/'generations.jsonl')
    meta=json.loads((OUT/'linux/metadata.json').read_text()); scoring=json.loads((OUT/'score-plan.json').read_text())
    for k in ['dataset_sha256','generations_sha256','decisions_sha256']: assert meta[k]==scoring[k]
    assert meta['score_plan_sha256']==sha256(OUT/'score-plan.json')
    labels=read_jsonl(OUT/'linux/evaluation.jsonl'); assert len(labels)==56
    labels={(r['task_id'],r['sample_index']):r for r in labels}; assert len(labels)==56
    import hashlib
    for r in rows: assert labels[r['task_id'],r['sample_index']]['code_sha256']==hashlib.sha256(r['code'].encode()).hexdigest()
    task_results=[]
    for t in plan['source_strata']:
        task_results.append({**t, **{a:labels[t['task_id'],10+i]['pass'] for i,a in enumerate(ARMS)}})
    rng=random.Random(20261004); contrasts={}
    for a in ARMS[1:]:
        diffs=[int(t['observed_trace'])-int(t[a]) for t in task_results]
        boot=sorted(sum(rng.choices(diffs,k=14))*100/14 for _ in range(10000))
        contrasts[a]=dict(wins=[t['task_id'] for t in task_results if t['observed_trace'] and not t[a]],
            losses=[t['task_id'] for t in task_results if t[a] and not t['observed_trace']],difference_pp=sum(diffs)*100/14,
            exploratory_task_bootstrap95_pp=[boot[249],boot[9749]],degenerate=len(set(diffs))==1)
    cost={}
    for arm in ARMS:
        group=[r for r in rows if r['arm']==arm]
        cost[arm]=dict(calls=len(group),input_tokens=sum(r['input_tokens'] for r in group),output_tokens=sum(r['output_tokens'] for r in group),
            model_seconds=sum(r['wall_seconds'] for r in group),peak_vram_bytes=max(r['peak_vram_bytes'] for r in group),
            parseable=sum(r['code_parses'] for r in group),cap_hits=sum(r['cap_hit'] for r in group))
    summary=dict(n=14,correct={a:sum(t[a] for t in task_results) for a in ARMS},contrasts=contrasts,cost=cost,
        completion_strata={str(c):dict(n=sum(t['source_complete']==c for t in task_results),correct={a:sum(t[a] for t in task_results if t['source_complete']==c) for a in ARMS}) for c in [True,False]},
        source_cost='Reused14 traces:18241 output tokens,1446 input tokens,1035.10 recorded model seconds; not free in an end-to-end system.',
        limitation=CFG['limitations'],uncertainty='Bootstrap is exploratory; a degenerate interval is not evidence of equivalence. No content-share ratio or confirmatory p-value.')
    write_json(OUT/'task-results.json',task_results);write_json(OUT/'summary.json',summary);print(json.dumps(summary,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','generate','freeze','analyze']);a=p.parse_args()
    {'prepare':prepare,'generate':generate,'freeze':freeze_score,'analyze':analyze}[a.stage]()
