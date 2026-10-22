"""Synthetic smoke test for the 8192 scoring path; hand-written programs only, no dataset rows.

inputs  --out DIR      Pack one six-task payload through cap8192_score.enrollment and the c1 payload
                       format (score-inputs layout), with literal tasks and expected states.
check   --output DIR   After `cap8192_score.py run --batch 0` in the restricted scorer container:
                       every candidate state must equal the expected one.

Runs in .github/workflows/cap8192-smoke.yml before any generation, so a broken image, import or
entrypoint shows up before GPU hours are spent.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import cap8192_score as scoring  # noqa: E402
from verifier_study.bigcode_budget import digest  # noqa: E402
from verifier_study.iid_pool_scoring import SELECTORS  # noqa: E402

TEST = ("import unittest\n"
        "class TestCases(unittest.TestCase):\n"
        "    def test_value(self):\n"
        "        self.assertEqual(task_func(%d), %d)\n"
        "    def test_other(self):\n"
        "        self.assertEqual(task_func(%d), %d)\n")
PROMPT = "def task_func(x):\n"
RIGHT = "def task_func(x):\n    return x + %d\n"
WRONG = "def task_func(x):\n    return x - %d\n"
CRASH = "def task_func(x):\n    raise RuntimeError('synthetic %d')\n"


def tasks():
    """Six literal tasks: (task_id, hidden row, selected codes, extra pool codes, expected states by code)."""
    out = []
    for i in range(6):
        tid = "Synthetic/%d" % i
        right, wrong, crash = RIGHT % i, WRONG % (i + 1), CRASH % i
        canonical = "    return x + %d\n" % (i if i != 5 else i + 7)  # task 5: the reference itself fails
        hidden = {"task_id": tid, "code_prompt": PROMPT, "canonical_solution": canonical,
                  "test_code": TEST % (1, 1 + i, 10, 10 + i)}
        valid = i != 5
        expected = {right: "success" if valid else "unknown", wrong: "failure" if valid else "unknown",
                    crash: "failure" if valid else "unknown"}
        selected = {"reasoning8192": right if i % 2 == 0 else wrong, "s1_first_eligible": wrong,
                    "s2_ast_cluster": right, "s3_seeded_random": crash}
        out.append((tid, hidden, selected, [right, wrong, crash, RIGHT % (i + 20)], expected, valid))
    return out


def inputs(target):
    target = Path(target)
    target.mkdir(parents=True)
    ids, entry, chosen, manifest, hidden, expected = [], {}, [], [], [], {}
    for tid, row, selected, pool, states, valid in tasks():
        ids.append(tid)
        entry[tid] = "task_func"
        hidden.append(row)
        for name in ("reasoning8192",) + SELECTORS:
            chosen.append({"task_id": tid, "selector": name, "status": "selected", "code": selected[name],
                           "pool_complete": True, "pool_lost_calls": 0})
        for index, code in enumerate(pool):
            manifest.append({"task_id": tid, "call_index": index, "code": code,
                             "code_sha256": hashlib.sha256(code.encode()).hexdigest()})
        expected[tid] = {hashlib.sha256(c.encode()).hexdigest(): s for c, s in states.items()}
        # Never selected and unscored by "c1": enrolled, and it fails (unknown under an invalid reference).
        expected[tid][hashlib.sha256(pool[-1].encode()).hexdigest()] = "failure" if valid else "unknown"
    # The first task's extra program counts as already scored in c1, so it must not be enrolled.
    first_extra = hashlib.sha256((RIGHT % 20).encode()).hexdigest()
    del expected[ids[0]][first_extra]
    batches = scoring.enrollment(ids, entry, chosen, manifest, {ids[0]: {first_extra}})
    enroll = {"scope": "synthetic smoke test", "batches": batches[:1]}
    payload = {"schema_version": 1, "enrollment_sha256": digest(enroll), "batch": batches[0], "hidden_rows": hidden}
    scoring.write(target / "enrollment.json", enroll)
    scoring.write(target / "batch-0.json", payload)
    scoring.write(target / "manifest.json", {"enrollment_sha256": digest(enroll), "logical_task_count": 48,
                                             "final_rows_returned": 0,
                                             "payload_sha256": {"0": {"canonical": digest(payload),
                                                                      "file": scoring.sha(target / "batch-0.json")}}})
    scoring.write(target / "expected.json", expected)
    scoring.c1score.load_batch(target, 0)  # the container's own check, run here first
    return expected


def check(output, expected):
    expected = json.loads(Path(expected).read_text())
    found = {}
    for line in (Path(output) / "scores" / "task-results.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        found[row["task_id"]] = row["candidate_states"]
    if found != expected:
        raise SystemExit("smoke_mismatch: " + json.dumps({"expected": expected, "found": found}, indent=1))
    return len(found)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["inputs", "check"])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected", type=Path)
    args = parser.parse_args()
    if args.mode == "inputs":
        print(json.dumps({"tasks": len(inputs(args.out))}))
    else:
        print(json.dumps({"tasks_matched": check(args.output, args.expected)}))


if __name__ == "__main__":
    main()
