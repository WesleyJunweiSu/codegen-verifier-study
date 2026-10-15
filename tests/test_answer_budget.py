import unittest
from verifier_study.answer_budget import schedule,call_input,verify_rows,decisions
from verifier_study.bigcode_budget import digest

class AnswerBudgetTests(unittest.TestCase):
    def setup_plan(self):
        cfg={'seed_namespace':'literal'};ids=['literal/0']
        calls=schedule(ids,[],cfg)
        p={'task_ids':ids,'schedule':calls,'close_id':9,'forced_suffix':[9,10],'newlines':[10],'sampling':{'eos_token_id':[99]},'max_new_output_tokens':12288}
        ins={(ids[0],a):{'input_ids':[1,2],'prelude':'','entry_point':'solve'} for a in ['reasoning','iid']}
        return p,ins
    def test_schedule_cache_is_call_identity_not_correctness(self):
        cfg={'seed_namespace':'x'}
        cached=[{'task_id':'x','arm':'reasoning'},{'task_id':'x','arm':'iid'}]
        calls=schedule(['x'],cached,cfg)
        self.assertEqual([r['stage'] for r in calls],['reserved_reason','reserved_answer'])
        self.assertEqual(sum(r['max_new_tokens'] for r in calls),4096)
    def test_forced_and_natural_closure_inputs(self):
        p,ins=self.setup_plan();call={'task_id':'literal/0','stage':'reserved_answer'}
        for out,expected,injected,removed in [([4,5],[1,2,4,5,9,10],[9,10],[]),([4,9],[1,2,4,9,10],[10],[]),([4,99],[1,2,4,9,10],[9,10],[99])]:
            ids,extra=call_input(call,ins,[{'task_id':'literal/0','stage':'reserved_reason','output_ids':out}],9,[9,10],[10],[99])
            self.assertEqual(ids,expected);self.assertEqual(extra,{'injected_ids':injected,'removed_terminal_eos_ids':removed})
        with self.assertRaisesRegex(ValueError,'first_close'):
            call_input(call,ins,[{'task_id':'literal/0','stage':'reserved_reason','output_ids':[9,4]}],9,[9,10],[10],[99])
    def test_replay_validation_detects_mutated_input_and_token_charge(self):
        p,ins=self.setup_plan();rows=[]
        for call in p['schedule']:
            ids,extra=call_input(call,ins,rows,9,[9,10],[10],[99])
            rows.append(dict(call,input_tokens=len(ids),input_ids_sha256=digest(ids),input_adaptation=extra,output_ids=[4],output_tokens=1,wall_seconds=1))
        verify_rows(p,ins,rows)
        rows[-1]['input_ids_sha256']='changed'
        with self.assertRaisesRegex(ValueError,'input_changed'):verify_rows(p,ins,rows)
        rows[-1]['input_ids_sha256']=digest(call_input(p['schedule'][-1],ins,rows[:-1],9,[9,10],[10],[99])[0]);rows[-1]['output_tokens']=2
        with self.assertRaisesRegex(ValueError,'invalid_token_charge'):verify_rows(p,ins,rows)
    def test_missing_answers_remain_unselected(self):
        p,ins=self.setup_plan();selected=decisions(p,ins,[],[],str)
        self.assertEqual(len(selected),3)
        self.assertTrue(all(x['code'] is None and not x['generation_complete'] for x in selected))
if __name__=='__main__':unittest.main()
