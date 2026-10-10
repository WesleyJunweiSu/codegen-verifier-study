import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from verifier_study.bigcode_budget import seed_for,arm_order,public_prelude,extract_and_gate,next_call,validate_rows,selections
C=json.loads((ROOT/'configs/bigcode-budget-development.json').read_text())

def small():
    c=copy.deepcopy(C);c['limits'].update(output_per_task_arm=6,iid_calls_per_task=3,max_calls=8,max_output_tokens=24)
    return c

def record(call,count,eligible=False):
    return {**call,'output_tokens':count,'output_ids':[1]*count,'wall_seconds':0.1,'selection':{'eligible':eligible,'code':'def f(): return 1' if eligible else ''}}

class BigCodeBudgetTests(unittest.TestCase):
    def test_prelude_preserves_imports_helpers_and_excludes_decorator(self):
        prompt='import math\r\ndef helper():\r\n    return 1\r\n@decorator\r\ndef target(x):\r\n    """task"""\r\n'
        self.assertEqual(public_prelude(prompt,'target'),'import math\r\ndef helper():\r\n    return 1\r\n')
        with self.assertRaises(ValueError):public_prelude('def f(): pass\ndef f(): pass','f')
    def test_incomplete_public_signature_has_exact_prelude(self):
        scaffold='import os\n\ndef target(\n    path,\n    flag=True\n):\n'
        self.assertEqual(public_prelude(scaffold,'target'),'import os\n\n')
        self.assertFalse(extract_and_gate('def target():','iid','','target')['eligible'])

    def test_format_gate_requires_actual_function_not_body_or_prelude(self):
        for raw in ['','return 1','pass','def other(): return 1','def f(): pass\ndef f(): pass']:
            self.assertFalse(extract_and_gate(raw,'iid','','f')['eligible'])
        self.assertFalse(extract_and_gate('pass','iid','def f(): return 2\n','f')['eligible'])
        r=extract_and_gate('```python\ndef f(x): return math.sqrt(x)\n```','iid','import math\n','f')
        self.assertTrue(r['eligible']);self.assertTrue(r['code'].startswith('import math\n'))
    def test_reasoning_boundary_and_first_fence(self):
        self.assertFalse(extract_and_gate('<think>```python\ndef f(): return 1\n```','reasoning','','f')['eligible'])
        raw='<think>```python\ndef other(): pass\n```</think>\n```python\ndef f(): return 1\n```<|im_end|>'
        self.assertTrue(extract_and_gate(raw,'reasoning','','f')['eligible'])
        for raw in ['```js\nwrong\n```\n```python\ndef f(): return 1\n```','```python\ndef f(): return 1']:
            self.assertFalse(extract_and_gate(raw,'iid','','f')['eligible'])
    def test_round_robin_budgets_and_selector_never_stops_pool(self):
        cfg=small();ids=['a','b'];out=[]
        while (call:=next_call(cfg,ids,out)) is not None:
            out.append(record(call,call['max_new_tokens'] if call['arm']=='reasoning' else min(2,call['max_new_tokens']),True))
        self.assertEqual(len(out),8)
        self.assertEqual({(r['task_id'],r['arm']) for r in out[:4]},{(t,a) for t in ids for a in cfg['arms']})
        self.assertEqual(sum(r['output_tokens'] for r in out),24)
        validate_rows(cfg,ids,out)
        self.assertTrue(all(s['selected_call_index']==0 and s['generation_complete'] for s in selections(cfg,ids,out)))
    def test_partial_last_call_eos_charge_and_different_seeds(self):
        cfg=small();ids=['a'];out=[]
        while (call:=next_call(cfg,ids,out)) is not None:
            count=min(4,call['max_new_tokens']);out.append(record(call,count))
        iid=[r for r in out if r['arm']=='iid'];self.assertEqual([r['max_new_tokens'] for r in iid],[6,2]);self.assertEqual([r['output_tokens'] for r in iid],[4,2])
        self.assertNotEqual(seed_for(cfg,'a','iid',0),seed_for(cfg,'a','iid',1))
        self.assertNotEqual(seed_for(cfg,'a','iid',0),seed_for(cfg,'a','reasoning',0))
        self.assertEqual(next_call(cfg,ids,out),None)
    def test_resume_rejects_duplicate_reordering_and_wrong_charge(self):
        cfg=small();ids=['a','b'];one=record(next_call(cfg,ids,[]),2)
        for invalid in [[one,one],[dict(one,seed=one['seed']+1)],[dict(one,output_tokens=0,output_ids=[])],[dict(one,output_tokens=3)]]:
            with self.assertRaises(ValueError):validate_rows(cfg,ids,invalid)
        self.assertEqual(next_call(cfg,ids,[one]),next_call(cfg,ids,json.loads(json.dumps([one]))))
    def test_incomplete_is_not_a_failed_answer(self):
        cfg=small();decisions=selections(cfg,['a','b'],[])
        self.assertTrue(all(r['status']=='generation_incomplete' and not r['generation_complete'] for r in decisions))
    def test_generation_checkpoint_seal_and_costs_with_fake_backend(self):
        # Predetermined strings are only AST-parsed, never executed.
        from contextlib import nullcontext
        from types import SimpleNamespace
        spec=importlib.util.spec_from_file_location('budget_cli_flow',ROOT/'scripts/bigcode_budget.py');cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
        cfg=small();cfg['limits']['cumulative_session_seconds']=120
        class Output:
            def __getitem__(self,key):return SimpleNamespace(tolist=lambda:[1,1])
        fake_torch=SimpleNamespace(tensor=lambda *a,**k:None,ones_like=lambda *a:None,manual_seed=lambda *a:None,inference_mode=nullcontext,cuda=SimpleNamespace(manual_seed_all=lambda *a:None,reset_peak_memory_stats=lambda:None,synchronize=lambda:None,max_memory_allocated=lambda:123))
        raw='</think>\n```python\ndef f(): return 1\n```'
        backend=SimpleNamespace(torch=fake_torch,model=SimpleNamespace(generate=lambda **k:Output()),tokenizer=SimpleNamespace(decode=lambda *a,**k:raw))
        inputs=[{'task_id':'a','arm':arm,'input_ids':[3,4],'input_ids_sha256':'fixture','prelude':'','entry_point':'f'} for arm in cfg['arms']]
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory);(out/'plan.json').write_text('{}')
            with patch.object(cli,'OUT',out),patch.object(cli,'CFG',cfg),patch.object(cli,'verified',return_value=({'task_ids':['a']},inputs)),patch.object(cli.subprocess,'check_output',return_value='20000\n'),patch.object(cli,'fingerprints',return_value={}),patch.object(cli,'git',return_value='fixture'),patch('verifier_study.generation.LocalCausalLM',return_value=backend) as load:
                cli.generate()
                data=cli.rows(out/'generations.jsonl');self.assertEqual(len(data),4);self.assertEqual(sum(x['output_tokens'] for x in data),8)
                self.assertEqual(sum(x['input_tokens'] for x in data),8)
                self.assertTrue(all(not (out/name).exists() for name in ['execution.lock','active-call.json','session-active.json']))
                self.assertEqual(len(cli.rows(out/'sessions.jsonl')),1)
                self.assertEqual(json.loads((out/'decision-freeze.json').read_text())['status'],'complete')
                before=(out/'generations.jsonl').read_bytes();cli.generate()
                self.assertEqual(load.call_count,1);self.assertEqual(before,(out/'generations.jsonl').read_bytes())

    def test_cli_resource_and_crash_guards_do_not_load_model(self):
        spec=importlib.util.spec_from_file_location('budget_cli',ROOT/'scripts/bigcode_budget.py');cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            with patch.object(cli,'OUT',out),patch.object(cli,'verified',return_value=({'task_ids':['a']},[])),patch.object(cli.subprocess,'check_output',return_value='1000\n'),patch.object(cli,'fingerprints',side_effect=AssertionError('must not load weights')):
                cli.generate();self.assertEqual(json.loads((out/'progress.json').read_text())['status'],'deferred_insufficient_vram')
                self.assertFalse((out/'generations.jsonl').exists())
                (out/'active-call.json').write_text('{}')
                with self.assertRaisesRegex(ValueError,'recovery_required'):cli.generate()

if __name__=='__main__':unittest.main()
