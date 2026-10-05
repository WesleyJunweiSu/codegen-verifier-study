import unittest
from verifier_study.trace_edits import edited_trace, seed_for, index_for, clustered_contrast


class TraceEditsTest(unittest.TestCase):
    def test_exact_local_edit(self):
        e=dict(original='count zero values',paraphrase='count entries equal to zero',error='count nonzero values')
        t='before; count zero values; after'
        self.assertEqual(edited_trace(t,e,'error'),'before; count nonzero values; after')
        self.assertEqual(edited_trace(t,e,'original'),t)
        for bad in [t+t, 'missing']:
            with self.assertRaises(AssertionError): edited_trace(bad,e,'paraphrase')
        with self.assertRaises(AssertionError): edited_trace(t,{**e,'error':'</think>'},'error')

    def test_seed_and_key_are_stable_distinct(self):
        self.assertEqual(seed_for('Mbpp/1',0),seed_for('Mbpp/1',0))
        self.assertNotEqual(seed_for('Mbpp/1',0),seed_for('Mbpp/1',1))
        self.assertEqual(len({index_for(a,s) for a in ['original','paraphrase','error'] for s in [0,1]}),6)

    def test_replicates_are_one_task_cluster(self):
        ts=[dict(replicates={'0':dict(a=True,b=False),'1':dict(a=False,b=True)})]
        r=clustered_contrast(ts,'a','b')
        self.assertEqual(r['independent_tasks'],1)
        self.assertEqual(r['difference_pp'],0)
        self.assertTrue(r['degenerate'])
