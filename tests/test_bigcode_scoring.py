import copy
import json
from pathlib import Path
import tempfile
import unittest
from verifier_study.bigcode_budget import digest,next_call,extract_and_gate,selections
from verifier_study.bigcode_scoring import verify_records,verify_generation,batches,aggregate
ROOT=Path(__file__).resolve().parents[1]


def fixture():
    cfg=json.loads((ROOT/"configs/bigcode-budget-development.json").read_text())
    cfg["task_count"]=2;cfg["limits"].update(output_per_task_arm=3,iid_calls_per_task=1,max_calls=4,max_output_tokens=12)
    ids=["literal/a","literal/b"]
    plan={"config":cfg,"task_ids":ids}
    inputs=[{"task_id":t,"arm":a,"input_ids":[5],"input_ids_sha256":digest([5]),"prelude":"","entry_point":"f"} for t in ids for a in cfg["arms"]]
    rows=[]
    while (call:=next_call(cfg,ids,rows)) is not None:
        raw=("</think>" if call["arm"]=="reasoning" else "")+"def f(): return 1"
        rows.append(dict(call,output_tokens=3,output_ids=[1,2,3],wall_seconds=.1,model=cfg["model"],input_tokens=1,input_ids_sha256=digest([5]),raw_output=raw,selection=extract_and_gate(raw,call["arm"],"","f"),session_id=0))
    decisions=selections(cfg,ids,rows)
    seal={"status":"complete","hidden_labels_read":False,"remaining_calls_exist":False,"model_calls":4,"output_tokens":12}
    sessions=[{"session_id":0,"status":"complete","wall_seconds":1}]
    return plan,inputs,rows,decisions,seal,sessions


class ScoringGates(unittest.TestCase):
    def test_closed_records(self):
        self.assertEqual(len(verify_records(*fixture())),4)
    def test_reject_selection_edit(self):
        for position in (2,3):
            args=list(fixture())
            if position==2:args[2][0]["selection"]["code"]="def f(): return 2"
            else:args[3][0]["code"]="def f(): return 2"
            with self.assertRaises(ValueError):verify_records(*args)
    def test_reject_input_cost_and_status_tampering(self):
        for key,value in [("input_tokens",99),("input_ids_sha256","bad"),("wall_seconds",float("nan")),("session_id",99)]:
            args=list(fixture());args[2][0][key]=value
            with self.assertRaises(ValueError):verify_records(*args)
        for key,value in [("model_calls",3),("output_tokens",9),("status","running"),("remaining_calls_exist",True),("hidden_labels_read",True)]:
            args=list(fixture());args[4][key]=value
            with self.assertRaises(ValueError):verify_records(*args)
    def test_partial_seal_preserves_missingness(self):
        plan,inputs,rows,_,seal,_=fixture();rows=rows[:1]
        seal.update(status="time_budget_exhausted",remaining_calls_exist=True,model_calls=1,output_tokens=3)
        decisions=selections(plan["config"],plan["task_ids"],rows)
        with self.assertRaisesRegex(ValueError,"premature_time_budget_seal"):
            verify_records(plan,inputs,rows,decisions,seal,[{"session_id":0,"status":"time_budget_exhausted","wall_seconds":1}])
        verify_records(plan,inputs,rows,decisions,seal,[{"session_id":0,"status":"time_budget_exhausted","wall_seconds":plan["config"]["limits"]["cumulative_session_seconds"]-1}])
        self.assertEqual(sum(d["generation_complete"] for d in decisions),1)
    def test_absent_seal_rejected_before_other_files(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"generation_not_sealed"):verify_generation(d,d)
            (Path(d)/"decision-freeze.json").write_text("{}")
            (Path(d)/"execution.lock").write_text("1")
            with self.assertRaisesRegex(ValueError,"recovery_required"):verify_generation(d,d)
    def test_fixed_batches_preserve_all_ids_and_arms(self):
        cfg=json.loads((ROOT/"configs/bigcode-budget-development.json").read_text())
        ids=["literal/"+str(k) for k in range(48)]
        decisions=selections(cfg,ids,[])
        value={"plan":{"config":cfg,"task_ids":ids},"decisions":decisions,"inputs":{(t,a):{"entry_point":"f"} for t in ids for a in cfg["arms"]}}
        out=batches(value)
        self.assertEqual([t["task_id"] for b in out for t in b["tasks"]],ids)
        self.assertTrue(all(len(b["tasks"])==12 and b["max_attempts"]==1 for b in out))
        self.assertEqual(sum(b["driver_seconds"] for b in out),9600)
        self.assertEqual(sum(b["max_program_runs"] for b in out),144)
    def test_missing_scores_do_not_disappear(self):
        ids=[str(k) for k in range(48)]
        result=aggregate(ids,[{"task_id":"0","outcomes":{"reasoning":"success","iid":"failure"}}])
        self.assertEqual(result["denominator"],48)
        self.assertEqual(result["accuracy"]["reasoning"]["unknown"],47)
        self.assertEqual(result["paired_difference_bounds"],[-46/48,1])
        self.assertIsNone(result["paired_point_estimate"])
        self.assertIn("descriptive",result["bootstrap"]["interpretation"])
    def test_all_known_paired_difference(self):
        ids=[str(k) for k in range(48)]
        rows=[{"task_id":t,"outcomes":{"reasoning":"success","iid":"failure"}} for t in ids]
        result=aggregate(ids,rows)
        self.assertEqual(result["paired_point_estimate"],1)
        self.assertEqual(result["bootstrap"]["lower_endpoint_95"],[1,1])
        self.assertEqual(result["known_wins"],48)
        with self.assertRaises(ValueError):aggregate(ids,rows+[rows[0]])
        with self.assertRaises(ValueError):aggregate(ids,[dict(rows[0],task_id="foreign")])
if __name__=="__main__": unittest.main()
