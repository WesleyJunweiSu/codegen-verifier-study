import copy
import unittest
from bigcode_selected_scorer import valid_pass, candidate_outcome, program_fits, run_task


def passed():
    return {"worker_exit_code": 0, "outer_watchdog_fired": False, "live_group_after_cleanup": [],
            "raw_status": "pass", "suite_counts": {"suite_completed": True, "loaded": 2, "tests_run": 2,
            "stopped": 2, "failures": 0, "errors": 0, "skipped": 0, "expected_failures": 0, "unexpected_successes": 0}}


class ScorerContracts(unittest.TestCase):
    def test_success_requires_full_positive_suite(self):
        self.assertTrue(valid_pass(passed()))
        for key, value in [("loaded",0),("tests_run",1),("stopped",1),("suite_completed",False),
                           ("skipped",1),("errors",1),("failures",1),("expected_failures",1),("unexpected_successes",1)]:
            row=passed(); row["suite_counts"][key]=value
            self.assertFalse(valid_pass(row),key)
        row=passed(); del row["suite_counts"]["loaded"]
        self.assertFalse(valid_pass(row))

    def test_invalid_reference_blocks_both_candidates(self):
        task={"id":"synthetic","reference":"ref","test_code":"test","arms":{
            arm:{"selected":"candidate","generation_complete":True} for arm in ("reasoning","iid")}}
        calls=[]
        def fake(code,test):
            calls.append(code)
            row=passed(); row["raw_status"]="fail"; return row
        result=run_task(task,fake)
        self.assertEqual(calls,["ref"])
        self.assertEqual([r["outcome"] for r in result["outcomes"].values()],["unknown","unknown"])

    def test_missing_selection_and_fixed_partial_generation(self):
        ref=passed()
        self.assertEqual(candidate_outcome(ref,None,True,False)["outcome"],"failure")
        self.assertEqual(candidate_outcome(ref,None,False,False)["outcome"],"unknown")
        self.assertEqual(candidate_outcome(ref,passed(),False,True)["outcome"],"success")
        self.assertEqual(candidate_outcome(ref,None,True,True)["outcome"],"unknown")

    def test_native_failures_and_outer_failures_are_separate(self):
        for status in ("fail","timeout"):
            row=passed(); row["raw_status"]=status; row["suite_counts"]={}
            self.assertEqual(candidate_outcome(passed(),row,True,True)["outcome"],"failure")
        for key,value in [("worker_exit_code",-9),("outer_watchdog_fired",True),
                          ("live_group_after_cleanup",[123]),("observer_error","IOError"),("raw_status","wrapper_exception")]:
            row=passed(); row[key]=value
            self.assertEqual(candidate_outcome(passed(),row,True,True)["outcome"],"unknown")

    def test_incomplete_raw_pass_is_unknown(self):
        row=passed(); row["suite_counts"]["tests_run"]=1
        self.assertEqual(candidate_outcome(passed(),row,True,True)["outcome"],"unknown")

    def test_budget_never_shortens_native_timeout(self):
        self.assertTrue(program_fits(0,600,0,18))
        self.assertTrue(program_fits(338,600,17,18))
        self.assertFalse(program_fits(338.001,600,17,18))
        self.assertFalse(program_fits(0,600,18,18))


if __name__ == "__main__":
    unittest.main()
