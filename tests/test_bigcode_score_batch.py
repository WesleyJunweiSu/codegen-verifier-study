import copy
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
import bigcode_score_batch as driver
from test_bigcode_selected_scorer import passed


def fixture():
    ids=["literal/"+str(i) for i in range(12)]
    tasks=[{"task_id":t,"entry_point":"f","arm_order":["iid","reasoning"],"decisions":[{"task_id":t,"arm":a,"code":"literal_candidate","generation_complete":True} for a in ["iid","reasoning"]]} for t in ids]
    hidden=[{"task_id":t,"code_prompt":"literal_","canonical_solution":"reference","test_code":"literal_test"} for t in ids]
    return {"batch_index":0,"tasks":tasks,"driver_seconds":2400,"max_program_runs":36,"max_attempts":1},hidden

class BatchKernel(unittest.TestCase):
    # All evaluator callbacks return fabricated JSON. No code strings executed.
    def test_fixed_order_durable_results_and_no_retry(self):
        batch,hidden=fixture();calls=[]
        def fake(code,test,entry): calls.append((code,test,entry));return passed()
        with tempfile.TemporaryDirectory() as d,patch.object(driver.base,"require_container",return_value={}):
            rows,summary=driver.score_batch(batch,hidden,d,evaluate=fake,clock=lambda:0)
            self.assertEqual(summary["program_runs"],36);self.assertEqual(len(rows),12)
            self.assertEqual(calls[0],("literal_reference","literal_test","f"))
            self.assertEqual(len(list(Path(d).glob("program-*.json"))),36)
            self.assertFalse((Path(d)/"active-program.json").exists())
            with self.assertRaises(FileExistsError):driver.score_batch(batch,hidden,d,evaluate=fake)
    def test_invalid_reference_skips_candidates(self):
        batch,hidden=fixture()
        def fake(*a):row=passed();row["raw_status"]="fail";return row
        with tempfile.TemporaryDirectory() as d,patch.object(driver.base,"require_container",return_value={}):
            rows,s=driver.score_batch(batch,hidden,d,evaluate=fake,clock=lambda:0)
            self.assertEqual(s["program_runs"],12)
            self.assertTrue(all(set(r["outcomes"].values())=={"unknown"} for r in rows))
    def test_budget_keeps_all_twelve_unknown_rows(self):
        batch,hidden=fixture();ticks=iter([0]+[2400]*100)
        with tempfile.TemporaryDirectory() as d,patch.object(driver.base,"require_container",return_value={}):
            rows,s=driver.score_batch(batch,hidden,d,evaluate=lambda *a: self.fail("No program budget"),clock=lambda:next(ticks))
            self.assertEqual(len(rows),12);self.assertEqual(s["program_runs"],0)
    def test_interrupted_program_retains_journal_and_blocks_retry(self):
        batch,hidden=fixture()
        def fake(*a):raise KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as d,patch.object(driver.base,"require_container",return_value={}):
            with self.assertRaises(KeyboardInterrupt):driver.score_batch(batch,hidden,d,evaluate=fake,clock=lambda:0)
            self.assertTrue((Path(d)/"active-program.json").exists())
            with self.assertRaises(FileExistsError):driver.score_batch(batch,hidden,d,evaluate=fake)
if __name__=="__main__":unittest.main()
