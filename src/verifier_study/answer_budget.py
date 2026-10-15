"""Pure answer-reservation planner. No model execution or hidden-data access."""
import hashlib
from .bigcode_budget import digest,extract_and_gate,seed_for

def answer_seed(tid):
    return int.from_bytes(hashlib.sha256(('answer-budget-20261015|'+tid).encode()).digest()[:4],'big')

def schedule(ids,cached,parent_config):
    cache={(r['task_id'],r['arm']) for r in cached}
    calls=[]
    for tid in ids:
        arms=sorted(['original','no_trace','reserved'],key=lambda a:hashlib.sha256((tid+'|'+a+'|20261015').encode()).hexdigest())
        for arm in arms:
            parent_arm='iid' if arm=='no_trace' else 'reasoning'
            if arm!='reserved' and (tid,parent_arm) in cache:continue
            for stage,cap in ([('reserved_reason',3072),('reserved_answer',1024)] if arm=='reserved' else [(arm,4096)]):
                calls.append({'task_id':tid,'stage':stage,'max_new_tokens':cap,
                    'seed':answer_seed(tid) if stage=='reserved_answer' else seed_for(parent_config,tid,parent_arm,0)})
    return calls

def call_input(call,inputs,rows,close_id,forced_suffix,newlines,eos):
    parent_arm='iid' if call['stage']=='no_trace' else 'reasoning'
    inp=inputs[(call['task_id'],parent_arm)]
    ids=list(inp['input_ids']);injected=[];trimmed=[]
    if call['stage']=='reserved_answer':
        first=next(r for r in rows if r['task_id']==call['task_id'] and r['stage']=='reserved_reason')
        prefix=list(first['output_ids'])
        if prefix and prefix[-1] in eos:trimmed=[prefix.pop()]
        if close_id in prefix:
            if prefix[-1]!=close_id:raise ValueError('reasoning_did_not_stop_at_first_close')
            injected=list(newlines)
        else:injected=list(forced_suffix)
        ids+=prefix+injected
    return ids,{'injected_ids':injected,'removed_terminal_eos_ids':trimmed}

def verify_rows(plan,inputs,rows):
    if len(rows)>len(plan['schedule']):raise ValueError('too_many_calls')
    previous=[]
    for expected,row in zip(plan['schedule'],rows):
        if any(row.get(k)!=v for k,v in expected.items()):raise ValueError('call_order_changed')
        ids,extra=call_input(expected,inputs,previous,plan['close_id'],plan['forced_suffix'],plan['newlines'],plan['sampling']['eos_token_id'])
        if row['input_ids_sha256']!=digest(ids) or row['input_tokens']!=len(ids) or row['input_adaptation']!=extra:raise ValueError('input_changed')
        out=row['output_ids']
        if not out or len(out)!=row['output_tokens'] or len(out)>expected['max_new_tokens'] or any(type(x)!=int or x<0 for x in out):raise ValueError('invalid_token_charge')
        if row['wall_seconds']<0:raise ValueError('invalid_cost')
        if expected['stage']=='reserved_reason' and plan['close_id'] in out and out.index(plan['close_id'])!=len(out)-1:raise ValueError('late_close_stop')
        previous.append(row)
    if sum(r['output_tokens'] for r in rows)>plan['max_new_output_tokens']:raise ValueError('global_token_budget')

def decisions(plan,inputs,cached,rows,decode):
    verify_rows(plan,inputs,rows)
    bykey={(r['task_id'],r['stage']):r for r in rows};cache={(r['task_id'],r['arm']):r for r in cached};out=[]
    for tid in plan['task_ids']:
        for arm in ['original','no_trace','reserved']:
            basearm='iid' if arm=='no_trace' else 'reasoning';inp=inputs[(tid,basearm)]
            old=cache.get((tid,basearm)) if arm!='reserved' else None
            row=bykey.get((tid,'reserved_answer' if arm=='reserved' else arm))
            if old:
                selected=old['selection'];complete=True;source='parent_cache'
            elif row:
                raw=row['raw_output']
                if arm=='reserved':
                    first=bykey[tid,'reserved_reason'];prefix=list(first['output_ids'])
                    if prefix and prefix[-1] in plan['sampling']['eos_token_id']:prefix.pop()
                    raw=decode(prefix+row['input_adaptation']['injected_ids'])+raw
                selected=extract_and_gate(raw,basearm,inp['prelude'],inp['entry_point']);complete=True;source='new'
            else:selected=None;complete=False;source='missing'
            out.append({'task_id':tid,'arm':arm,'code':selected['code'] if selected and selected['eligible'] else None,
                'generation_complete':complete,'selection':selected,'source':source})
    return out
