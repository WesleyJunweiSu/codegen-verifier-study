import unittest
from bigcode_scoring_runtime import child_validity, checked, join_until_exit
from bigcode_selected_scorer import candidate_outcome
from test_bigcode_selected_scorer import passed

class ChildStatusContracts(unittest.TestCase):
    def row(self,exit=0,alive=False,elapsed=.1,terminated=False,raw="pass"):
        row=passed();row["raw_status"]=raw
        row["native_children"]=[{"exit_code":exit,"alive_after_evaluation":False,"termination_requested":terminated,
           "joins":[{"alive":alive,"elapsed_seconds":elapsed,"exit_code":None if alive else exit}]}]
        return row
    def test_join_uses_exitcode_without_waiting_on_inherited_sentinel(self):
        now=[0.0];waits=[]
        def native(wait): waits.append(wait);now[0]+=wait
        join_until_exit(native,lambda:7,242,clock=lambda:now[0])
        self.assertEqual(waits,[.1])
        now[0]=0;waits.clear()
        join_until_exit(native,lambda:None,.25,clock=lambda:now[0])
        self.assertAlmostEqual(now[0],.25)
        self.assertTrue(all(x<=.1 for x in waits))
    def test_healthy(self): self.assertEqual(child_validity(self.row()),"normal")
    def test_early_crash_is_unknown_not_candidate_timeout(self):
        for exit in (0,7,-9,-15):
            row=checked(self.row(exit=exit,raw="timeout"))
            self.assertTrue(row["child_validity"].startswith("unknown"))
            self.assertEqual(candidate_outcome(passed(),row,True,True)["outcome"],"unknown")
    def test_true_native_deadline(self):
        row=self.row(exit=-15,alive=True,elapsed=242,terminated=True,raw="timeout")
        row["suite_counts"]={}
        self.assertEqual(child_validity(row),"native_deadline")
        self.assertEqual(candidate_outcome(passed(),checked(row),True,True)["outcome"],"failure")
    def test_completed_suite_cleanup_hang_is_unknown(self):
        row=self.row(exit=-15,alive=True,elapsed=242,terminated=True,raw="timeout")
        self.assertTrue(child_validity(row).startswith("unknown"))
    def test_missing_or_multiple_observations(self):
        row=self.row();row["native_children"]*=2
        self.assertTrue(child_validity(row).startswith("unknown"))
        self.assertTrue(child_validity({}).startswith("unknown"))
    def test_failure_survives_normal_child_exit(self):
        row=checked(self.row(raw="fail"))
        self.assertEqual(candidate_outcome(passed(),row,True,True)["outcome"],"failure")
if __name__ == "__main__": unittest.main()
