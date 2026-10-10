"""Pure planning/selection for fixed BigCodeBench development; never execute code."""
import ast
import hashlib
import json
import re

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def seed_for(cfg,task_id,arm,index):
    value=f"{cfg['seed_namespace']}|{task_id}|{arm}|{index}"
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:4],'big')

def arm_order(cfg,task_id):
    bit=seed_for(cfg,task_id,'arm-order',0)%2
    return ['reasoning','iid'] if bit==0 else ['iid','reasoning']

def public_prelude(code_prompt,entry_point):
    try:
        tree=ast.parse(code_prompt)
    except IndentationError:
        # Public code_prompt may end at the signature. Parse a temporary body
        # only to locate the definition; never return or execute that body.
        tree=ast.parse(code_prompt+'\n    pass\n')
    defs=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==entry_point]
    if len(defs)!=1: raise ValueError('ambiguous_public_entry_point')
    node=defs[0];start=min([node.lineno]+[d.lineno for d in node.decorator_list])
    return ''.join(code_prompt.splitlines(keepends=True)[:start-1])

def extract_and_gate(raw,arm,prelude,entry_point):
    if arm not in ('reasoning','iid'): raise ValueError('unknown_arm')
    complete='</think>' in raw if arm=='reasoning' else None
    if arm=='reasoning':
        if not complete: return {'eligible':False,'reason':'unclosed_thinking','code':'','thinking_complete':False}
        raw=raw.split('</think>',1)[1]
    for marker in ('<|im_end|>','<|endoftext|>'): raw=raw.split(marker,1)[0]
    raw=raw.strip()
    if '```' in raw:
        fragment=raw.split('```',1)[1]
        header,sep,rest=fragment.partition('\n')
        if not sep or header.strip().lower() not in ('','python') or '```' not in rest:
            return {'eligible':False,'reason':'invalid_first_fence','code':'','thinking_complete':complete}
        raw=rest.split('```',1)[0].strip()
    reason='empty'
    if raw:
        code=prelude+raw
        try:
            tree=ast.parse(code)
            # Require target definition in model output itself, not a prelude helper.
            own=ast.parse(raw)
            definitions=[n for n in own.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==entry_point]
            if len(definitions)==1: return {'eligible':True,'reason':'eligible','code':code,'thinking_complete':complete}
            reason='missing_or_duplicate_entry_point'
        except (SyntaxError,ValueError):reason='syntax_invalid'
    return {'eligible':False,'reason':reason,'code':prelude+raw if raw else '', 'thinking_complete':complete}

def next_call(cfg,task_ids,rows):
    used={};counts={}
    for r in rows:
        key=(r['task_id'],r['arm'])
        used[key]=used.get(key,0)+r['output_tokens']
        counts[key]=counts.get(key,0)+1
    for index in range(cfg['limits']['iid_calls_per_task']):
        for tid in task_ids:
            arms=arm_order(cfg,tid) if index==0 else ['iid']
            for arm in arms:
                key=(tid,arm);remaining=cfg['limits']['output_per_task_arm']-used.get(key,0)
                if counts.get(key,0)==index and remaining>0:
                    return {'task_id':tid,'arm':arm,'call_index':index,'seed':seed_for(cfg,tid,arm,index),'max_new_tokens':remaining}
    return None

def validate_rows(cfg,task_ids,rows):
    prefix=[]
    for row in rows:
        expected=next_call(cfg,task_ids,prefix)
        if expected is None or any(row.get(k)!=v for k,v in expected.items()):raise ValueError('invalid_call_order_or_budget')
        ids=row.get('output_ids')
        if not isinstance(ids,list) or not all(type(v) is int and v>=0 for v in ids):raise ValueError('invalid_output_ids')
        if row.get('output_tokens')!=len(ids) or not 1<=len(ids)<=expected['max_new_tokens']:raise ValueError('invalid_token_charge')
        if row.get('wall_seconds',-1)<0:raise ValueError('invalid_cost')
        prefix.append(row)
    if len(rows)>cfg['limits']['max_calls'] or sum(r['output_tokens'] for r in rows)>cfg['limits']['max_output_tokens']:raise ValueError('global_budget_exceeded')

def selections(cfg,task_ids,rows):
    validate_rows(cfg,task_ids,rows)
    result=[]
    for tid in task_ids:
        for arm in cfg['arms']:
            group=[r for r in rows if r['task_id']==tid and r['arm']==arm]
            eligible=next((r for r in group if r['selection']['eligible']),None)
            finished=(len(group)>= (1 if arm=='reasoning' else cfg['limits']['iid_calls_per_task']) or sum(r['output_tokens'] for r in group)>=cfg['limits']['output_per_task_arm'])
            result.append({'task_id':tid,'arm':arm,'selected_call_index':None if eligible is None else eligible['call_index'],'code':None if eligible is None else eligible['selection']['code'],'generation_complete':finished,'status':'selected' if eligible else ('no_eligible_candidate' if finished else 'generation_incomplete')})
    return result
