"""Execution-evidence selectors: probe source, selection rules, bindings and the outcome join.

Only hand-written synthetic programs are executed here (in-process, like the
evaluator's module exec); pool candidates are never run outside the container.
"""
import hashlib
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import iid_evidence as driver
from verifier_study import iid_evidence as ev
from verifier_study import iid_pool_scoring

PROMPT = '''import math

def task_func(x):
    """
    Square a number.

    Example:
    >>> task_func(3)
    9
    >>> print("no want")
    >>> task_func("a")
    Traceback (most recent call last):
    ...
    TypeError: bad operand
    """
'''


def run_probe(code, task_examples):
    """Mirror bigcodebench.eval.unsafe_execute: exec code + test code in one module, collect failure traces."""
    module = types.ModuleType("__test__")
    exec(compile(code + "\n" + ev.probe_test_code(task_examples), "__test__.py", "exec"), module.__dict__)
    result = unittest.TestResult()
    unittest.TestLoader().loadTestsFromTestCase(module.TestCases).run(result)
    details = {test.id().split(".")[-1]: trace for test, trace in result.failures + result.errors}
    return {"program_index": 1, "raw_status": "fail", "raw_details": details}


def calls_of(*codes):
    return [(i, c) for i, c in enumerate(codes)]


class ProbeTests(unittest.TestCase):
    def test_examples_are_parsed_in_order_with_wants_and_exceptions(self):
        found = ev.examples(PROMPT)
        self.assertEqual([e[0].strip() for e in found], ['task_func(3)', 'print("no want")', 'task_func("a")'])
        self.assertEqual(found[0][1], "9\n")
        self.assertIsNone(found[0][2])
        self.assertEqual(found[2][2], "TypeError: bad operand\n")

    def test_probe_reports_match_ran_and_expected_exception(self):
        code = "def task_func(x):\n    if isinstance(x, str):\n        raise TypeError('bad operand')\n    return x * x\n"
        records = ev.parse_probe(run_probe(code, ev.examples(PROMPT)), 3)
        self.assertEqual([r["status"] for r in records], ["match", "ran", "match"])
        self.assertEqual(records[2]["exception"], "TypeError")

    def test_probe_reports_mismatch_exception_and_hashes_output(self):
        code = "def task_func(x):\n    return x + x\n"
        records = ev.parse_probe(run_probe(code, ev.examples(PROMPT)), 3)
        self.assertEqual([r["status"] for r in records], ["mismatch", "ran", "mismatch"])
        same = ev.parse_probe(run_probe("def task_func(x):\n    return x + x  # other text\n", ev.examples(PROMPT)), 3)
        self.assertEqual(ev.signature(records), ev.signature(same))
        crash = ev.parse_probe(run_probe("def task_func(x):\n    return undefined\n", [["task_func(1)\n", "1\n", None]]), 1)
        self.assertEqual((crash[0]["status"], crash[0]["exception"]), ("exception", "NameError"))

    def test_memory_addresses_do_not_split_behaviours(self):
        a = ev.parse_probe(run_probe("def task_func():\n    return object()\n", [["task_func()\n", "", None]]), 1)
        b = ev.parse_probe(run_probe("def task_func():\n    return object()\n", [["task_func()\n", "", None]]), 1)
        self.assertEqual(ev.signature(a), ev.signature(b))

    def test_evaluator_timeout_stops_the_remaining_examples(self):
        code = ("class TimeoutException(Exception):\n    pass\n"
                "def task_func(x):\n    raise TimeoutException('Timed out!')\n")
        records = ev.parse_probe(run_probe(code, [["task_func(1)\n", "1\n", None], ["task_func(2)\n", "", None]]), 2)
        self.assertEqual([r["status"] for r in records], ["timeout", "not_reached"])

    def test_missing_or_malformed_probe_is_none(self):
        self.assertIsNone(ev.parse_probe({"raw_status": "not_run"}, 1))
        self.assertIsNone(ev.parse_probe({"program_index": 1, "raw_details": {"ALL": "SyntaxError"}}, 1))
        good = run_probe("def task_func(x):\n    return x\n", [["task_func(1)\n", "1\n", None]])
        self.assertIsNone(ev.parse_probe(good, 2))


class SelectionTests(unittest.TestCase):
    def probes(self, mapping):
        return {ev.code_sha(code): records for code, records in mapping.items()}

    def test_no_signal_reduces_to_s2(self):
        a, b = "def f():\n    return 1\n", "def f():\n    return 2\n"
        calls = calls_of(a, b, b)
        same = [{"status": "ran", "output_sha256": "x"}]
        probes = self.probes({a: same, b: same})
        for use_wants in (True, False):
            self.assertEqual(ev.choose(calls, probes, use_wants)["code_sha256"], ev.code_sha(ev.s2_pick(calls)[1]))
        self.assertEqual(ev.s2_pick(calls)[1], b)

    def test_e1_prefers_matches_and_e2_votes_by_behaviour(self):
        right, wrong = "def f():\n    return 1\n", "def f():\n    return 2\n"
        calls = calls_of(right, wrong, wrong, wrong)
        probes = self.probes({right: [{"status": "match", "output_sha256": "a"}],
                              wrong: [{"status": "mismatch", "output_sha256": "b"}]})
        self.assertEqual(ev.choose(calls, probes, True)["code_sha256"], ev.code_sha(right))
        self.assertEqual(ev.choose(calls, probes, False)["code_sha256"], ev.code_sha(wrong))

    def test_missing_probes_rank_last_unless_all_missing(self):
        crash, ok = "def f(:\n", "def f():\n    return 1\n"
        calls = calls_of(crash, crash, crash, ok)
        probes = self.probes({crash: None, ok: [{"status": "ran", "output_sha256": "a"}]})
        for use_wants in (True, False):
            self.assertEqual(ev.choose(calls, probes, use_wants)["code_sha256"], ev.code_sha(ok))
        nothing = self.probes({crash: None, ok: None})
        self.assertEqual(ev.choose(calls, nothing, False)["code_sha256"], ev.code_sha(ev.s2_pick(calls)[1]))

    def test_tied_behaviour_groups_fall_back_to_s2_inside_their_union(self):
        a, b, c = "def f():\n    return 1\n", "def f():\n    return 2\n", "def f():\n    return 3\n"
        calls = calls_of(c, a, b)
        probes = self.probes({a: [{"status": "ran", "output_sha256": "1"}], b: [{"status": "ran", "output_sha256": "2"}],
                              c: [{"status": "ran", "output_sha256": "3"}]})
        chosen = ev.choose(calls, probes, False)
        self.assertEqual((chosen["tied_groups"], chosen["code_sha256"]), (3, ev.code_sha(c)))

    def test_decision_reads_identification_bounds(self):
        self.assertEqual(ev.decision({"paired_difference_bounds": [0.02, 0.04]}), "positive")
        self.assertEqual(ev.decision({"paired_difference_bounds": [-0.02, 0.04]}), "null")
        self.assertEqual(ev.decision({"paired_difference_bounds": [-0.06, -0.02]}), "negative")

    def test_aggregate_matches_the_c1_analysis_math(self):
        ids = ["BigCodeBench/%d" % i for i in range(48)]
        cycle = ["success", "failure", "unknown", "failure", "success", "failure"]
        rows = [{"task_id": t, "outcomes": {arm: cycle[(i + k) % 6] for k, arm in enumerate(iid_pool_scoring.ARMS)}}
                for i, t in enumerate(ids)]
        old = iid_pool_scoring.aggregate(ids, rows)
        new = ev.aggregate(ids, rows, arms=iid_pool_scoring.ARMS, contrasts=iid_pool_scoring.CONTRASTS)
        self.assertEqual(old["accuracy"], new["accuracy"])
        self.assertEqual(old["contrasts"], new["contrasts"])


class RealRepositoryTests(unittest.TestCase):
    def test_bindings_hold_and_s2_recomputes_for_all_48(self):
        checked = driver.verify()  # raises on a changed binding or an S2 mismatch
        self.assertEqual(len(checked["task_ids"]), 48)
        self.assertEqual(sum(len(v) for v in checked["calls"].values()), 456)

    def test_probe_batches_cover_every_unique_program_within_limits(self):
        checked = driver.verify()
        ids = checked["task_ids"]
        batches = ev.probe_batches(ids, dict.fromkeys(ids, "task_func"), dict.fromkeys(ids, []), checked["manifest"])
        sizes = [sum(len(t["candidates"]) for t in b["tasks"]) for b in batches]
        self.assertEqual(sum(sizes), 393)
        self.assertLessEqual(max(sizes), ev.MAX_PROGRAM_RUNS)

    def test_config_binds_the_card_and_implementation(self):
        cfg = json.loads((driver.ROOT / driver.CONFIG).read_text(encoding="utf-8"))
        for path in (driver.RUN + "/experiment-card.md", "src/verifier_study/iid_evidence.py", "scripts/iid_evidence.py",
                     "docker/iid-evidence/Dockerfile", ".github/workflows/iid-evidence.yml",
                     driver.C1 + "/pool-manifest.json", driver.C1 + "/selected-decisions.json"):
            self.assertIn(path, cfg["bindings"])
        self.assertEqual(len([p for p in cfg["bindings"] if p.endswith("task-results.jsonl")]), 8)


class PrepareTests(unittest.TestCase):
    def test_prepare_writes_bound_batches_from_public_rows_only(self):
        checked = driver.verify()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            parquet = d / "source.parquet"
            parquet.write_bytes(b"stand-in")
            checked["config"] = dict(checked["config"], source=dict(checked["config"]["source"],
                                     source_sha256=hashlib.sha256(b"stand-in").hexdigest()))
            rows = {t: {"task_id": t, "complete_prompt": PROMPT, "entry_point": "task_func"} for t in checked["task_ids"]}
            with patch.object(driver, "verify", lambda root=None: checked), \
                    patch.object(driver, "project_public", lambda root, path: rows):
                summary = driver.prepare(out=d / "inputs", parquet=parquet)
                self.assertEqual(summary["unique_programs"], 393)
                self.assertEqual(set(summary["examples"].values()), {3})
                with self.assertRaises(ValueError):
                    driver.prepare(out=d / "inputs", parquet=parquet)
            batch = json.loads((d / "inputs" / "batch-0.json").read_text())
            self.assertEqual(len(batch["tasks"][0]["examples"]), 3)
            self.assertNotIn("test_code", json.dumps(batch))


class PipelineTests(unittest.TestCase):
    """run_batch -> select -> analyze on the real pool with fake probe results; no program runs."""

    def fake_inputs(self, folder):
        checked = driver.verify()
        ids = checked["task_ids"]
        task_examples = {t: [["task_func()\n", "1\n", None]] for t in ids}
        batches = ev.probe_batches(ids, dict.fromkeys(ids, "task_func"), task_examples, checked["manifest"])
        files = {}
        for b in batches:
            path = folder / ("batch-%d.json" % b["batch_index"])
            driver.durable(path, b)
            files[str(b["batch_index"])] = driver.sha(path)
        driver.durable(folder / "inputs-manifest.json", {"batch_sha256": files})
        return batches

    def fake_evaluate(self, code, test_code, entry_point):
        # Every program "matches" the example: no signal, so E1 = E2 = S2.
        trace = "AssertionError: " + ev.PROBE_MARK + json.dumps([{"status": "match", "output_sha256": "z"}])
        return {"raw_status": "fail", "raw_details": {"test_probe": trace}}

    def test_no_signal_pipeline_reproduces_s2_outcomes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            inputs, artifacts, out = d / "inputs", d / "artifacts", d / "out"
            inputs.mkdir()
            out.mkdir()
            batches = self.fake_inputs(inputs)
            import bigcode_selected_scorer as base
            with patch.object(base, "require_container", lambda: None):
                for b in batches:
                    driver.run_batch(b, artifacts / ("evidence-%d" % b["batch_index"]), evaluate=self.fake_evaluate)
            driver.select(inputs=inputs, artifacts=artifacts, out=out)
            decisions = json.loads((out / "selector-decisions.json").read_text())
            self.assertFalse(decisions["hidden_outcomes_read"])
            for row in decisions["decisions"]:
                self.assertEqual(row["e1_examples_then_behaviour"]["code_sha256"], row["s2_ast_cluster"]["code_sha256"])
            analysis = driver.analyze(out=out, report=d / "report.md")
            acc = analysis["aggregate"]["accuracy"]
            self.assertEqual({k: acc["s2_ast_cluster"][k] for k in ("success", "failure", "unknown")},
                             {"success": 12, "failure": 35, "unknown": 1})
            self.assertEqual(acc["e1_examples_then_behaviour"], acc["s2_ast_cluster"])
            self.assertEqual(analysis["decision"], "null")
            with self.assertRaises(ValueError):
                driver.select(inputs=inputs, artifacts=artifacts, out=out)

    def test_tampered_probe_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            inputs, artifacts = d / "inputs", d / "artifacts"
            inputs.mkdir()
            batches = self.fake_inputs(inputs)
            import bigcode_selected_scorer as base
            with patch.object(base, "require_container", lambda: None):
                driver.run_batch(batches[0], artifacts / "evidence-0", evaluate=self.fake_evaluate)
            program = artifacts / "evidence-0" / "program-001.json"
            data = json.loads(program.read_text())
            data["raw_details"]["test_probe"] = "AssertionError: " + ev.PROBE_MARK + json.dumps([{"status": "mismatch"}])
            program.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                driver.load_probes(driver.ROOT, inputs, artifacts)

    def test_batch_budget_leaves_later_programs_unprobed(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "inputs").mkdir()
            batch = self.fake_inputs(d / "inputs")[0]
            ticks = iter(range(0, 100000, 500))
            import bigcode_selected_scorer as base
            with patch.object(base, "require_container", lambda: None):
                summary = driver.run_batch(batch, d / "out", evaluate=self.fake_evaluate, clock=lambda: next(ticks))
            lines = [json.loads(x) for x in (d / "out" / "probes.jsonl").read_text().splitlines()]
            self.assertLess(summary["program_runs"], len(lines))
            self.assertTrue(all(x["records"] is None for x in lines if x["raw_status"] == "not_run"))


if __name__ == "__main__":
    unittest.main()
