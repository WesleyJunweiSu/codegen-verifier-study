"""Independent saved-artifact checks; no generation or candidate execution."""
import hashlib
import json
import math
from pathlib import Path
import sys

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[1]
sys.path.insert(0, str(ROOT/'src'))
from verifier_study.io import read_jsonl, sha256, write_json
from verifier_study.frozen_decisions import validate_decisions
from verifier_study.trace_replay import ARMS, validate_rows, input_digest

plan=json.loads((RUN/'plan.json').read_text())
inputs=json.loads((RUN/'inputs.json').read_text())
rows=read_jsonl(RUN/'generations.jsonl'); decisions=read_jsonl(RUN/'frozen-decisions.jsonl')
scoring=json.loads((RUN/'score-plan.json').read_text())
meta=json.loads((RUN/'linux/metadata.json').read_text())
summary=json.loads((RUN/'summary.json').read_text())
for path,digest in plan['source_hashes'].items(): assert sha256(ROOT/path)==digest,path
assert plan['inputs_digest']==input_digest(inputs)
assert scoring['inputs_sha256']==sha256(RUN/'inputs.json')
assert scoring['plan_sha256']==sha256(RUN/'plan.json')
validate_rows(rows,inputs,512);validate_decisions(scoring,rows,decisions)
assert len(rows)==len(decisions)==56
for name in ['generations','decisions','dataset']: assert meta[name+'_sha256']==scoring[name+'_sha256']
assert (RUN/'linux/decisions.jsonl').read_bytes()==(RUN/'frozen-decisions.jsonl').read_bytes()
labels=read_jsonl(RUN/'linux/evaluation.jsonl')
labels={(r['task_id'],r['sample_index']):r for r in labels}
assert len(labels)==56
for r in rows: assert labels[r['task_id'],r['sample_index']]['code_sha256']==hashlib.sha256(r['code'].encode()).hexdigest()
for a in ARMS:
    g=[r for r in rows if r['arm']==a]
    assert sum(labels[r['task_id'],r['sample_index']]['pass'] for r in g)==summary['correct'][a]
    assert summary['cost'][a]['output_tokens']==sum(r['output_tokens'] for r in g)
    assert summary['cost'][a]['input_tokens']==sum(r['input_tokens'] for r in g)
for tid in plan['task_ids']:
    arms={r['arm']:r for r in inputs if r['task_id']==tid}
    assert len(arms['observed_trace']['input_ids'])==len(arms['filler_trace']['input_ids'])
    assert len({r['seed'] for r in arms.values()})==1
    assert arms['half_trace']['trace_tokens']==arms['observed_trace']['trace_tokens']//2
    assert arms['no_trace']['trace_tokens']==0
parent=ROOT/'runs'/plan['config']['parent_run']
old_labels={(r['task_id'],r['sample_index']):r['pass'] for r in read_jsonl(parent/'linux/evaluation.jsonl')}
tasks=json.loads((RUN/'task-results.json').read_text())
same_as_source=[t['task_id'] for t in tasks if t['observed_trace']==old_labels[t['task_id'],4]]
incomplete=[r for r in rows if r['arm']=='observed_trace' and not r['source_complete']]
assert len(incomplete)==6
w=len(summary['contrasts']['filler_trace']['wins']); l=len(summary['contrasts']['filler_trace']['losses'])
n=w+l
# Post-hoc uncertainty sanity check, explicitly separate from frozen bootstrap.
exact=min(1.,2*sum(math.comb(n,k) for k in range(min(w,l)+1))/(2**n)) if n else 1.
audit=dict(status='passed',scored_rows=56,independent_tasks=14,source_correct=sum(old_labels[t['task_id'],4] for t in tasks),
    observed_replay_outcomes_identical_to_source=len(same_as_source),
    incomplete_source_replay=dict(n=6,parseable=sum(r['code_parses'] for r in incomplete),correct=sum(labels[r['task_id'],r['sample_index']]['pass'] for r in incomplete)),
    posthoc_union_correct=sum(any(t[a] for a in ARMS) for t in tasks),
    posthoc_union_note='Oracle coverage only; not a frozen deployable selector or system accuracy improvement.',
    primary_discordant_pairs=n,posthoc_exact_sign_diagnostic_two_sided=exact,
    uncertainty_note='Unplanned diagnostic illustrates discreteness at only4 discordant pairs. Frozen bootstrap is exploratory; its positive lower endpoint is not independent confirmation.',
    total_new_input_tokens=sum(r['input_tokens'] for r in rows),total_new_output_tokens=sum(r['output_tokens'] for r in rows),
    model_seconds=sum(r['wall_seconds'] for r in rows),peak_vram_bytes=max(r['peak_vram_bytes'] for r in rows),
    scoring_workflow=json.loads((RUN/'linux/workflow.json').read_text()))
write_json(RUN/'audit-results.json',audit)
print(json.dumps(audit,indent=2))
