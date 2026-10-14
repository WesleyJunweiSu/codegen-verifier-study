"""Saved-evidence audit and full48 analysis; never execute benchmark programs."""
import json,hashlib,sys
from pathlib import Path
from collections import Counter
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from verifier_study.bigcode_scoring import verify_generation,aggregate
from bigcode_selected_scorer import candidate_outcome

R=ROOT/'runs/bigcode-budget-development-20261010'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def lines(p):return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x]
def save(name,value):(R/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8',newline='\n')

def main():
    v=verify_generation(ROOT,R);ids=v['plan']['task_ids'];decisions={(d['task_id'],d['arm']):d for d in v['decisions']}
    generations=lines(R/'generations.jsonl');bykey={(g['task_id'],g['arm']):g for g in generations}
    gen={'enrolled_tasks':48,'tasks_with_calls':len({g['task_id'] for g in generations}),'calls':len(generations),
         'session_seconds':sum(s['wall_seconds'] for s in lines(R/'sessions.jsonl')),'arms':{},'status':'time_budget_exhausted'}
    for arm in ['reasoning','iid']:
        rows=[g for g in generations if g['arm']==arm]
        gen['arms'][arm]={'calls':len(rows),'input_tokens':sum(g['input_tokens'] for g in rows),
            'output_tokens':sum(g['output_tokens'] for g in rows),'generation_wall_seconds':sum(g['wall_seconds'] for g in rows),
            'peak_vram_bytes':max((g['peak_vram_bytes'] for g in rows),default=None),
            'cap_hits':sum(g['cap_hit'] for g in rows),'soft_time_limit_reached':sum(g['soft_time_limit_reached'] for g in rows),
            'thinking_complete':sum(g['selection']['thinking_complete'] is True for g in rows) if arm=='reasoning' else None,
            'selected_answers':sum(decisions[t,arm]['code'] is not None for t in ids),
            'selection_reasons':dict(Counter(g['selection']['reason'] for g in rows))}
    save('generation-summary.json',gen)
    enrollment=read(R/'score-inputs/enrollment.json');results=[];cost=[];checks={};matrix=[]
    for index in range(4):
        a=R/('scoring-batch-%d'%index)
        if not a.exists():continue
        batch=enrollment['batches'][index];expected=[t['task_id'] for t in batch['tasks']]
        p=a/'scores/task-results.jsonl';rows=lines(p) if p.exists() else []
        assert [r['task_id'] for r in rows]==expected[:len(rows)],'result_order'
        programs=sorted((a/'scores').glob('program-*.json'))
        assert len(programs)<=36,'program_budget'
        for r in rows:
            reference=r['programs']['reference']
            for arm in ['reasoning','iid']:
                d=decisions[r['task_id'],arm]
                expected_outcome=candidate_outcome(reference,r['programs'].get(arm),d['generation_complete'],d['code'] is not None)
                assert expected_outcome['outcome']==r['outcomes'][arm] and expected_outcome['reason']==r['reasons'][arm],'classification_changed'
            for value in r['programs'].values():
                if 'program_index' in value:assert value==read(a/('scores/program-%03d.json'%value['program_index'])),'program_journal_mismatch'
            results.append(r)
        meta=read(a/'job-metadata.json');assert meta['GITHUB_SHA']=='fa0ed8ee6c121e9b9cf216f89df1995841fe43ea' and meta['GITHUB_RUN_ATTEMPT']=='1'
        if (a/'container-inspect.json').exists():
            c=read(a/'container-inspect.json')[0];h=c['HostConfig']
            assert h['NetworkMode']=='none' and h['ReadonlyRootfs'] and h['CapDrop']==['ALL'] and 'no-new-privileges' in h['SecurityOpt']
            assert h['Memory']==h['MemorySwap']==3*1024**3 and h['NanoCpus']==2*10**9 and h['PidsLimit']==128
            assert c['Config']['User']=='65534:65534'
        if (a/'pin-audit.json').exists():assert not read(a/'pin-audit.json')['mismatches']
        summary=read(a/'scores/summary.json') if (a/'scores/summary.json').exists() else None
        if summary:assert summary['batch_index']==index and summary['program_runs']==len(programs) and summary['driver_seconds']<=2400
        cost.append({'batch_index':index,'program_runs':len(programs),'driver_summary':summary,'active_program_unresolved':(a/'scores/active-program.json').exists(),
                     'build_exit':(a/'build-exit-code.txt').read_text().strip() if (a/'build-exit-code.txt').exists() else None,
                     'container_exit':(a/'run-exit-code.txt').read_text().strip() if (a/'run-exit-code.txt').exists() else None})
    bytask={r['task_id']:r for r in results}
    for tid in ids:
        row={'task_id':tid,'arms':{}}
        for arm in ['reasoning','iid']:
            g=bykey.get((tid,arm));r=bytask.get(tid)
            row['arms'][arm]={'generated':g is not None,'output_tokens':g['output_tokens'] if g else 0,
                'selected':decisions[tid,arm]['code'] is not None,'generation_complete':decisions[tid,arm]['generation_complete'],
                'outcome':r['outcomes'][arm] if r else 'unknown','reason':r['reasons'][arm] if r else 'scoring_row_absent'}
        matrix.append(row)
    paired=aggregate(ids,[{'task_id':r['task_id'],'outcomes':r['outcomes']} for r in results])
    reasons={a:dict(Counter(r['arms'][a]['reason'] for r in matrix)) for a in ['reasoning','iid']}
    result={'generation':gen,'aggregate':paired,'outcome_reasons':reasons,'scoring_batches':cost,
            'batches_imported':len(cost),'all_scoring_rows_received':len(results)==48,'model_accuracy_gain_claim':False,
            'limitations':['Budget exhausted before15tasks and before later iid rounds','First-valid selection is weak; output caps do not equal realized compute','Unknowns retained; endpoint bootstrap not a coverage-guaranteed interval','Development only; no final100/reserve78 access;2024 benchmark not contamination-free','Same-agent nonblind evidence audit; observer not adversarially tamper-proof']}
    save('development-analysis.json',result);save('development-task-matrix.json',matrix)
    print(json.dumps({'generation':gen,'aggregate':paired,'outcome_reasons':reasons,'batches_imported':len(cost)},indent=2))

if __name__=='__main__':main()
