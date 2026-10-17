"""Literal JSON contracts; no model calls or generated/test program execution."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import trace_content_score as driver
import prepare_trace_content_scores as prepare
import analyze_trace_content as analysis
from bigcode_transport import pack, digest
from verifier_study.trace_content_scoring import ARMS, batches, aggregate, merge_anchor
from test_bigcode_selected_scorer import passed


def fixture():
    ids = ["BigCodeBench/657", "BigCodeBench/509", "BigCodeBench/1039"] + ["literal/"+str(i) for i in range(3,48)]
    decisions = [{"task_id": tid, "arm": arm, "code": "literal_"+arm, "generation_complete": True}
                 for tid in ids for arm in ARMS]
    verified = {"plan": {"task_ids": ids}, "decisions": decisions,
                "inputs": {(tid, arm): {"entry_point": "f"} for tid in ids for arm in ARMS}}
    enrollment = {"scope": "visible_selected_answers_only", "generation_bindings": {}, "anchor_bindings": {},
                  "batches": batches(verified)}
    hidden = [{"task_id": tid, "code_prompt": "literal_", "canonical_solution": "reference", "test_code": "literal_test"} for tid in ids[:12]]
    public = {tid: {"code_prompt": "literal_", "entry_point": "f"} for tid in ids[:12]}
    anchors = [{"task_id": tid, "arms": {"reserved": {"outcome": "unknown" if tid in ids[:3] else "success", "reason": "literal"}}} for tid in ids]
    return verified, enrollment, hidden, public, anchors


class TraceContentScoring(unittest.TestCase):
    def test_only96_new_decisions_and_fixed_limits(self):
        verified, enrollment, _, _, _ = fixture()
        choices = [d for b in enrollment["batches"] for t in b["tasks"] for d in t["decisions"]]
        self.assertEqual(len(choices), 96)
        self.assertEqual({d["arm"] for d in choices}, {"filler", "empty"})
        self.assertTrue(all((b["driver_seconds"], b["max_program_runs"], b["max_attempts"]) == (2400,36,1) for b in enrollment["batches"]))
        verified["decisions"].pop()
        with self.assertRaisesRegex(ValueError, "three_arm_decision_keys"):
            batches(verified)

    def test_reference_first_no_anchor_execution_and657_never_retried(self):
        _, enrollment, hidden, _, _ = fixture()
        calls = []
        def fake(code, test, entry):
            calls.append(code)
            return passed()
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            rows, summary = driver.score_batch(enrollment["batches"][0], hidden, directory, evaluate=fake, clock=lambda:0)
            self.assertEqual(summary["program_runs"], 33)
            self.assertEqual(calls[::3], ["literal_reference"]*11)
            self.assertNotIn("literal_saved_prefix", calls)
            self.assertEqual(rows[0]["outcomes"], {"filler":"unknown", "empty":"unknown"})
            self.assertEqual(rows[0]["programs"]["reference"]["raw_status"], "cached_invalid_reference")
            with self.assertRaises(FileExistsError):
                driver.score_batch(enrollment["batches"][0], hidden, directory, evaluate=fake)

    def test_reference_failure_affects_new_controls_without_erasing_old_anchor(self):
        verified, enrollment, hidden, _, anchors = fixture()
        def fake(*args):
            value=passed();value["raw_status"]="fail";return value
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            rows, summary=driver.score_batch(enrollment["batches"][0],hidden,directory,evaluate=fake,clock=lambda:0)
            self.assertEqual(summary["program_runs"],11)
            self.assertTrue(all(set(r["outcomes"].values())=={"unknown"} for r in rows))
        merged=merge_anchor(verified["plan"]["task_ids"],anchors,rows)
        self.assertEqual(merged[3]["outcomes"],{"saved_prefix":"success","filler":"unknown","empty":"unknown"})

    def test_generation_missingness_is_not_failure(self):
        _,enrollment,hidden,_,_=fixture()
        for task in enrollment["batches"][0]["tasks"]:
            for choice in task["decisions"]:
                choice.update(code=None,generation_complete=choice["arm"]=="empty")
        with tempfile.TemporaryDirectory() as directory,patch.object(driver.base,"require_container",return_value={}):
            rows,summary=driver.score_batch(enrollment["batches"][0],hidden,directory,evaluate=lambda *a:passed(),clock=lambda:0)
            self.assertEqual(summary["program_runs"],11)
            self.assertTrue(all(r["outcomes"]=={"filler":"unknown","empty":"failure"} for r in rows[1:]))

    def test_budget_and_interruption_preserve_unknowns_and_block_retry(self):
        _,enrollment,hidden,_,_=fixture();ticks=iter([0]+[2400]*100)
        with tempfile.TemporaryDirectory() as directory,patch.object(driver.base,"require_container",return_value={}):
            rows,summary=driver.score_batch(enrollment["batches"][0],hidden,directory,evaluate=lambda *a:self.fail("No budget"),clock=lambda:next(ticks))
            self.assertEqual(len(rows),12);self.assertEqual(summary["program_runs"],0)
        def crash(*args):raise KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as directory,patch.object(driver.base,"require_container",return_value={}):
            with self.assertRaises(KeyboardInterrupt):driver.score_batch(enrollment["batches"][0],hidden,directory,evaluate=crash,clock=lambda:0)
            self.assertTrue((Path(directory)/"active-program.json").exists())
            with self.assertRaises(FileExistsError):driver.score_batch(enrollment["batches"][0],hidden,directory,evaluate=crash)

    def test_transport_tamper_and_cached_reference_policy_rejected(self):
        _,enrollment,hidden,public,_=fixture();payload=pack(enrollment,0,hidden,public)
        manifest={"logical_task_count":48,"final_rows_returned":0,"enrollment_sha256":digest(enrollment),"payload_sha256":{"0":{"canonical":digest(payload)}}}
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            for name,value in (("enrollment.json",enrollment),("manifest.json",manifest),("batch-0.json",payload)):
                (folder/name).write_text(json.dumps(value))
            self.assertEqual(driver.load_batch(folder,0),(enrollment["batches"][0],hidden))
            payload["hidden_rows"][0]["test_code"]+="changed"
            (folder/"batch-0.json").write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError,"payload_hash_mismatch"):driver.load_batch(folder,0)

    def test_merge_anchors_and_full48_matrix_bounds(self):
        verified,_,_,_,anchors=fixture();ids=verified["plan"]["task_ids"]
        rows=[{"task_id":tid,"outcomes":{"filler":"failure","empty":"success"}} for tid in ids[3:]]
        merged=merge_anchor(ids,anchors,rows);result=aggregate(ids,merged)
        self.assertEqual(result["accuracy"]["saved_prefix"],{"success":45,"failure":0,"unknown":3,"bounds":[45/48,1]})
        primary=result["contrasts"]["saved_prefix_minus_filler"]
        self.assertEqual((primary["known_wins"],primary["known_losses"],primary["known_pairs"]),(45,0,45))
        self.assertEqual(primary["paired_difference_bounds"],[42/48,1])
        self.assertEqual(primary["matrix"]["unknown"]["unknown"],3)
        self.assertEqual(primary["bootstrap"]["seed"],20261017)
        anchors[0]["arms"]["reserved"]["outcome"]="success"
        with self.assertRaisesRegex(ValueError,"old_unknown_changed"):merge_anchor(ids,anchors,rows)
        anchors[0]["arms"]["reserved"]["outcome"]="unknown"
        with self.assertRaisesRegex(ValueError,"cached_invalid_reference_repaired"):
            merge_anchor(ids,anchors,rows+[{"task_id":ids[0],"outcomes":{"filler":"success","empty":"unknown"}}])

    def test_saved_record_audit_reclassifies_two_controls_and_cached657(self):
        verified,enrollment,hidden,_,_=fixture();batch=enrollment["batches"][0]
        with tempfile.TemporaryDirectory() as directory,patch.object(driver.base,"require_container",return_value={}):
            folder=Path(directory)
            rows,summary=driver.score_batch(batch,hidden,folder/"scores",evaluate=lambda *a:passed(),clock=lambda:0)
            metadata={"GITHUB_SHA":"literal_sha","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"1",
                "GITHUB_REPOSITORY":"WesleyJunweiSu/codegen-verifier-study",
                "GITHUB_WORKFLOW_REF":"WesleyJunweiSu/codegen-verifier-study/.github/workflows/trace-content-score.yml@refs/heads/main",
                "INPUT_RUN":"bigcode-trace-content-20261017"}
            runtime={"batch_index":0,"max_attempts":1,"driver_seconds":2400,
                "isolation":{"uid":65534,"cap_effective":"0000000000000000","no_new_privileges":"1"}}
            for name,value in (("job-metadata.json",metadata),("workflow.json",{"workflow_id":"1","source_commit":"literal_sha"}),
                               ("runtime.json",runtime),("pin-audit.json",{"mismatches":[]})):
                (folder/name).write_text(json.dumps(value))
            choices={(d["task_id"],d["arm"]):d for d in verified["decisions"]}
            with patch.object(analysis,"audit_isolation",return_value=None):
                actual,cost,invalid=analysis.audit_batch(folder,batch,choices,hidden,"1","literal_sha")
            self.assertEqual(actual,rows);self.assertEqual(cost["recorded_program_runs"],33)
            self.assertEqual([r["task_id"] for r in invalid],["BigCodeBench/657"])

    def test_export_seal_commit_and_no_retry_host_guards(self):
        with patch.object(prepare,"verify_generation",side_effect=ValueError("generation_not_sealed")),patch.object(prepare,"verify_release") as release:
            with self.assertRaisesRegex(ValueError,"generation_not_sealed"):prepare.main()
            release.assert_not_called()
        with tempfile.TemporaryDirectory() as directory,patch.object(prepare,"ROOT",Path(directory)),patch.object(prepare,"verify_generation",return_value={"bindings":{}}),patch.object(prepare,"verify_release",return_value={}),patch.object(prepare,"sha",return_value="literal"),patch.object(prepare,"committed",side_effect=ValueError("uncommitted_freeze")):
            with self.assertRaisesRegex(ValueError,"uncommitted_freeze"):prepare.main()
            self.assertEqual(list(Path(directory).iterdir()),[])
        for number,attempt in (("2","1"),("1","2")):
            with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","GITHUB_RUN_NUMBER":number,"GITHUB_RUN_ATTEMPT":attempt}),patch("sys.argv",["x","validate"]),patch.object(driver,"validate") as validate:
                with self.assertRaisesRegex(ValueError,"no_scoring_retries"):driver.main()
                validate.assert_not_called()
        with patch("sys.argv",["x","run"]),patch.object(driver,"load_batch") as load:
            with self.assertRaises((RuntimeError,SystemExit)):driver.main()
            load.assert_not_called()


if __name__=="__main__":unittest.main()
