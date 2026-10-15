"""Literal-only contracts; no benchmark data or candidate strings are executed."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import answer_budget_real_score as real
import answer_budget_score_batch as driver
import prepare_answer_budget_scores as prepare
from bigcode_transport import digest, pack
from verifier_study.answer_budget_scoring import ARMS, aggregate, aggregate_artifacts, batches
from test_bigcode_selected_scorer import passed


def fixture():
    ids = ["literal/" + str(i) for i in range(48)]
    decisions = [{"task_id": tid, "arm": arm, "code": "literal_candidate_" + arm,
                  "generation_complete": True} for tid in ids for arm in ARMS]
    verified = {"plan": {"task_ids": ids}, "decisions": decisions,
                "inputs": {(tid, arm): {"entry_point": "f"} for tid in ids for arm in ("reasoning", "iid")}}
    enrollment = {"scope": "visible_selected_answers_only", "generation_bindings": {}, "batches": batches(verified)}
    hidden = [{"task_id": tid, "code_prompt": "literal_", "canonical_solution": "reference",
               "test_code": "literal_test"} for tid in ids[:12]]
    public = {tid: {"code_prompt": "literal_", "entry_point": "f"} for tid in ids[:12]}
    return verified, enrollment, hidden, public


class ThreeArmScoring(unittest.TestCase):
    def test_four_batches_all144_and_hash_order(self):
        verified, enrollment, _, _ = fixture()
        self.assertEqual(len(enrollment["batches"]), 4)
        self.assertEqual(sum(len(t["decisions"]) for b in enrollment["batches"] for t in b["tasks"]), 144)
        for batch in enrollment["batches"]:
            self.assertEqual((batch["driver_seconds"], batch["max_program_runs"], batch["max_attempts"]), (3300, 48, 1))
        verified["decisions"].pop()
        with self.assertRaisesRegex(ValueError, "three_arm_decision_keys"):
            batches(verified)

    def test_kernel48_programs_reference_first_and_no_retry(self):
        _, enrollment, hidden, _ = fixture()
        batch = enrollment["batches"][0]
        calls = []
        def fake(code, test, entry):
            calls.append(code)
            return passed()
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            rows, summary = driver.score_batch(batch, hidden, directory, evaluate=fake, clock=lambda: 0)
            self.assertEqual(summary["program_runs"], 48)
            self.assertEqual(calls[::4], ["literal_reference"] * 12)
            self.assertEqual([r["task_id"] for r in rows], [r["task_id"] for r in hidden])
            self.assertEqual(len(list(Path(directory).glob("program-*.json"))), 48)
            self.assertFalse((Path(directory) / "active-program.json").exists())
            with self.assertRaises(FileExistsError):
                driver.score_batch(batch, hidden, directory, evaluate=fake, clock=lambda: 0)

    def test_invalid_reference_makes_all_arms_unknown(self):
        _, enrollment, hidden, _ = fixture()
        def fake(*args):
            result = passed()
            result["raw_status"] = "fail"
            return result
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            rows, summary = driver.score_batch(enrollment["batches"][0], hidden, directory, evaluate=fake, clock=lambda: 0)
            self.assertEqual(summary["program_runs"], 12)
            self.assertTrue(all(set(r["outcomes"].values()) == {"unknown"} for r in rows))

    def test_interrupted_generation_unknown_vs_complete_no_selection_failure(self):
        _, enrollment, hidden, _ = fixture()
        for task in enrollment["batches"][0]["tasks"]:
            for choice in task["decisions"]:
                if choice["arm"] == "reserved":
                    choice.update(code=None, generation_complete=False)
                if choice["arm"] == "original":
                    choice.update(code=None, generation_complete=True)
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            rows, summary = driver.score_batch(enrollment["batches"][0], hidden, directory, evaluate=lambda *a: passed(), clock=lambda: 0)
            self.assertEqual(summary["program_runs"], 24)
            self.assertTrue(all(r["outcomes"] == {"reserved": "unknown", "original": "failure", "no_trace": "success"} for r in rows))

    def test_budget_keeps_full_batch_unknown_and_crash_journal_blocks_retry(self):
        _, enrollment, hidden, _ = fixture()
        ticks = iter([0] + [3300] * 100)
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            rows, summary = driver.score_batch(enrollment["batches"][0], hidden, directory,
                evaluate=lambda *a: self.fail("No complete program budget"), clock=lambda: next(ticks))
            self.assertEqual(len(rows), 12)
            self.assertEqual(summary["program_runs"], 0)
        def interrupted(*args):
            raise KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as directory, patch.object(driver.base, "require_container", return_value={}):
            with self.assertRaises(KeyboardInterrupt):
                driver.score_batch(enrollment["batches"][0], hidden, directory, evaluate=interrupted, clock=lambda: 0)
            self.assertTrue((Path(directory) / "active-program.json").exists())
            with self.assertRaises(FileExistsError):
                driver.score_batch(enrollment["batches"][0], hidden, directory, evaluate=interrupted, clock=lambda: 0)

    def test_transport_roundtrip_and_tamper_rejection(self):
        _, enrollment, hidden, public = fixture()
        payload = pack(enrollment, 0, hidden, public)
        manifest = {"logical_task_count": 48, "final_rows_returned": 0,
                    "enrollment_sha256": digest(enrollment), "payload_sha256": {"0": {"canonical": digest(payload)}}}
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name, value in (("enrollment.json", enrollment), ("manifest.json", manifest), ("batch-0.json", payload)):
                (folder / name).write_text(json.dumps(value))
            self.assertEqual(real.load_batch(folder, 0), (enrollment["batches"][0], hidden))
            payload["batch"]["tasks"][0]["decisions"][0]["code"] += "tampered"
            (folder / "batch-0.json").write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError, "payload_hash_mismatch"):
                real.load_batch(folder, 0)

    def test_full48_bounds_pair_matrices_and_absent_batches(self):
        verified, enrollment, _, _ = fixture()
        ids = verified["plan"]["task_ids"]
        rows = [{"task_id": ids[0], "outcomes": {"original": "failure", "no_trace": "success", "reserved": "success"}},
                {"task_id": ids[1], "outcomes": {"original": "success", "no_trace": "failure", "reserved": "failure"}}]
        result = aggregate(ids, rows)
        self.assertEqual(result["denominator"], 48)
        self.assertEqual(result["accuracy"]["reserved"], {"success": 1, "failure": 1, "unknown": 46, "bounds": [1 / 48, 47 / 48]})
        comparison = result["contrasts"]["reserved_minus_original"]
        self.assertEqual((comparison["known_wins"], comparison["known_losses"], comparison["known_pairs"]), (1, 1, 2))
        self.assertEqual(comparison["paired_difference_bounds"], [-46 / 48, 46 / 48])
        self.assertEqual(comparison["matrix"]["unknown"]["unknown"], 46)
        self.assertIsNone(comparison["paired_point_estimate"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            self.assertEqual(aggregate_artifacts(enrollment, [(0, path)]), result)
            with self.assertRaisesRegex(ValueError, "duplicate_batch"):
                aggregate_artifacts(enrollment, [(0, path), (0, path)])
            with self.assertRaisesRegex(ValueError, "batch_result_order"):
                aggregate_artifacts(enrollment, [(1, path)])

    def test_second_dispatch_and_host_execution_refused_before_payload(self):
        for run_number, attempt in (("2", "1"), ("1", "2")):
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GITHUB_RUN_NUMBER": run_number,
                 "GITHUB_RUN_ATTEMPT": attempt}), patch("sys.argv", ["x", "validate"]), patch.object(real, "validate") as validate:
                with self.assertRaisesRegex(ValueError, "no_scoring_retries"):
                    real.main()
                validate.assert_not_called()
        with patch("sys.argv", ["x", "run"]), patch.object(real, "load_batch") as load:
            with self.assertRaises((RuntimeError, SystemExit)):
                real.main()
            load.assert_not_called()

    def test_hidden_cache_export_refused_before_seal_or_commit(self):
        with patch.object(prepare, "verify_generation", side_effect=ValueError("generation_not_sealed")), \
                patch.object(prepare, "verify_release") as release:
            with self.assertRaisesRegex(ValueError, "generation_not_sealed"):
                prepare.main()
            release.assert_not_called()
        with tempfile.TemporaryDirectory() as directory, patch.object(prepare, "ROOT", Path(directory)), \
                patch.object(prepare, "verify_generation", return_value={"bindings": {}}), \
                patch.object(prepare, "verify_release", return_value={}), \
                patch.object(prepare, "sha", return_value="literal_hash"), \
                patch.object(prepare, "committed", side_effect=ValueError("uncommitted_freeze")):
            with self.assertRaisesRegex(ValueError, "uncommitted_freeze"):
                prepare.main()
            self.assertEqual(list(Path(directory).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
