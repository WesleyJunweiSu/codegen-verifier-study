"""Saved-evidence corruption/unknown contracts using literal records only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import analyze_answer_budget as analysis
import answer_budget_score_batch as driver
from test_answer_budget_scoring import fixture
from test_bigcode_selected_scorer import passed


def saved_fixture(folder):
    verified, enrollment, hidden, _ = fixture()
    batch = enrollment["batches"][0]
    with patch.object(driver.base, "require_container", return_value={}):
        driver.score_batch(batch, hidden, folder / "scores", evaluate=lambda *args: passed(), clock=lambda: 0)
    metadata = {"GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REPOSITORY": "WesleyJunweiSu/codegen-verifier-study", "INPUT_RUN": analysis.RUN.name,
        "GITHUB_WORKFLOW_REF": "WesleyJunweiSu/codegen-verifier-study/.github/workflows/answer-budget-score.yml@refs/heads/main"}
    analysis.save(folder / "job-metadata.json", metadata)
    analysis.save(folder / "workflow.json", {"workflow_id": "42", "source_commit": "a" * 40})
    analysis.save(folder / "runtime.json", {"batch_index": 0, "driver_seconds": 3300, "max_attempts": 1,
        "isolation": {"uid": 65534, "cap_effective": "0000000000000000", "no_new_privileges": "1"}})
    analysis.save(folder / "pin-audit.json", {"mismatches": {}})
    analysis.save(folder / "container-inspect.json", [{"HostConfig": {"NetworkMode": "none", "ReadonlyRootfs": True,
        "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"], "Memory": 3 * 1024 ** 3,
        "MemorySwap": 3 * 1024 ** 3, "NanoCpus": 2 * 10 ** 9, "PidsLimit": 128, "Privileged": False},
        "Config": {"User": "65534:65534"}, "Mounts": [{"Destination": "/inputs", "RW": False}, {"Destination": "/output", "RW": True}]}])
    return batch, {(d["task_id"], d["arm"]): d for d in verified["decisions"]}, hidden


class SavedAnswerBudgetAudit(unittest.TestCase):
    def test_report_retains_unknown_bounds_and_both_matrices(self):
        ids = ["literal/" + str(i) for i in range(48)]
        paired = analysis.aggregate(ids, [])
        generation = {"arms": {arm: {"selected_answers": 0} for arm in analysis.ARMS}, "status": "literal_incomplete",
            "recorded_new_calls": 31, "recovery_recorded_calls": 0, "observed_new_output_tokens": 100,
            "new_output_token_bounds": [100, 1124], "observed_new_input_tokens": 100,
            "recorded_new_model_seconds": 1, "recovery_session_seconds": 1, "elapsed_seconds_charged_including_downtime": 2,
            "reserved_stages": {"prefix_calls": 1, "natural_closures": 0, "answer_calls": 0, "forced_closure_answers": 0}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "literal-report.md"
            analysis.write_report(path, {"aggregate": paired, "generation": generation},
                {"recorded_program_runs": 0, "summed_completed_driver_seconds": 0, "batches_without_driver_summary": [0, 1, 2, 3]},
                {"raw_files_verified": 4, "workflow_id": "42", "source_commit": "a" * 40})
            report = path.read_text(encoding="utf-8")
            self.assertIn("Primary: reserved versus original", report)
            self.assertIn("Secondary: reserved versus no_trace", report)
            self.assertIn("[-100.00, 100.00] percentage points", report)
            self.assertIn("unknowns are not silently counted as failures", report)

    def test_complete_batch_and_code_hash_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            batch, decisions, hidden = saved_fixture(folder)
            rows, cost, invalid = analysis.audit_batch(folder, batch, decisions, hidden, "42", "a" * 40)
            self.assertEqual((len(rows), cost["recorded_program_runs"], invalid), (12, 48, []))
            path = folder / "scores/program-001.json"
            record = analysis.read(path)
            record["code_sha256"] = "0" * 64
            analysis.save(path, record)
            with self.assertRaisesRegex(ValueError, "program_code_binding"):
                analysis.audit_batch(folder, batch, decisions, hidden, "42", "a" * 40)

    def test_classification_and_source_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            batch, decisions, hidden = saved_fixture(folder)
            with self.assertRaisesRegex(ValueError, "import_provenance"):
                analysis.audit_batch(folder, batch, decisions, hidden, "43", "a" * 40)
            path = folder / "scores/task-results.jsonl"
            rows = analysis.lines(path)
            rows[0]["outcomes"]["reserved"] = "failure"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "classification_mismatch"):
                analysis.audit_batch(folder, batch, decisions, hidden, "42", "a" * 40)

    def test_archive_bytes_and_extra_records_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "imported"
            folder.mkdir()
            path = Path(directory) / "evidence.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("raw.json", '{"literal": 1}\n')
            (folder / "raw.json").write_bytes(b'{"literal": 1}\n')
            analysis.save(folder / "workflow.json", {})
            self.assertEqual(analysis.archive_audit(path, folder)["raw_file_count"], 1)
            (folder / "unexpected.txt").write_text("extra")
            with self.assertRaisesRegex(ValueError, "unexpected_imported_files"):
                analysis.archive_audit(path, folder)
            (folder / "raw.json").write_text("changed")
            with self.assertRaisesRegex(ValueError, "imported_file_changed"):
                analysis.archive_audit(path, folder)

    def test_partial_attempt_preserves_unattached_program_cost(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            batch, decisions, hidden = saved_fixture(folder)
            # Literal crash after programs but before the final task row. Preserve
            # every raw record; absence of summary makes this an incomplete job.
            (folder / "scores/summary.json").unlink()
            path = folder / "scores/task-results.jsonl"
            rows = analysis.lines(path)[:-1]
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            result, cost, _ = analysis.audit_batch(folder, batch, decisions, hidden, "42", "a" * 40)
            self.assertEqual(len(result), 11)
            self.assertEqual(cost["recorded_program_runs"], 48)
            self.assertEqual(cost["unattached_program_records"], [45, 46, 47, 48])
            self.assertIsNone(cost["driver_summary"])


if __name__ == "__main__":
    unittest.main()
