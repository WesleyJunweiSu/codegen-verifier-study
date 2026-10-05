"""Local, exactly-once text replacement and task-cluster summaries."""
import hashlib
import random
from verifier_study.trace_replay import seed_for as parent_seed

ARMS = ('original', 'paraphrase', 'error')


def edited_trace(trace, edit, arm):
    assert arm in ARMS
    old = edit['original']
    assert old and trace.count(old) == 1, 'Edit target must match exactly once'
    for text in [old, edit['paraphrase'], edit['error']]:
        assert text and all(x not in text for x in ['<think>', '</think>', '<|im_end|>', '```'])
    assert len({old, edit['paraphrase'], edit['error']}) == 3
    if arm == 'original': return trace
    before, after = trace.split(old)
    return before + edit[arm] + after


def seed_for(tid, replicate):
    assert replicate in (0, 1)
    return parent_seed(tid) if replicate == 0 else int(hashlib.sha256(f'trace-edits:20261005:{tid}:1'.encode()).hexdigest()[:8],16)


def index_for(arm, replicate):
    return 20 + replicate*3 + ARMS.index(arm)


def clustered_contrast(task_rows, left, right):
    diffs=[sum(int(t['replicates'][str(s)][left])-int(t['replicates'][str(s)][right]) for s in (0,1))/2 for t in task_rows]
    rng=random.Random(20261005);n=len(diffs)
    draws=sorted(sum(rng.choices(diffs,k=n))*100/n for _ in range(10000))
    return dict(difference_pp=sum(diffs)*100/n,task_bootstrap95_pp=[draws[249],draws[9749]],
        task_positive=sum(x>0 for x in diffs),task_negative=sum(x<0 for x in diffs),task_zero=sum(x==0 for x in diffs),
        degenerate=len(set(diffs))==1,independent_tasks=n)
