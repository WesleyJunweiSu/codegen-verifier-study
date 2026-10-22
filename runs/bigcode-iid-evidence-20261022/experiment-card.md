# P1: execution-evidence selector on the fixed c1 iid pool

Status: **FROZEN** (2026-10-22), not run. Written with the [experiment-design](../../skills/experiment-design/SKILL.md) skill. No generation, no GPU, no host execution. One dispatch of `.github/workflows/iid-evidence.yml` after this card, `configs/iid-evidence.json` and the implementation are merged to `main`.

## Card

**Run ID / parents / source commit.** `bigcode-iid-evidence-20261022`. Parents: `bigcode-iid-pool-20261018-c1` (sealed pool cb18ed2, scored by iid-pool-score.yml run 39197286956, imported by run 39727660728), `bigcode-public-enrollment-20261007` (pinned public projection and the static example review in `public-portability-review.json`), `bigcode-answer-budget-20261015` (anchors). Source: the `main` commit that merges this card.

**Question and hypothesis.** The c1 pool holds a passing candidate for 18 of 48 tasks, but the three non-executing selectors pick one for at most 12, the same as a single sample. Can behaviour on the task's own public docstring examples, executed in the restricted scorer, pick passing candidates more often than S2? Hypothesis: yes, by a few tasks; the oracle caps the gain at 6.

**Strongest alternative explanations.**
1. Public examples are weak oracles. The 2026-10-07 static review found 168 example fragments, 69 with an expected output, in 41 of 48 tasks, and many need files, network, seeds or exact float rendering. A null result can mean "the examples carry little signal", not "execution evidence is useless".
2. Behaviour agreement rewards shared errors: if most samples make the same mistake, the largest behaviour group is wrong (behavioural disagreement is not a correctness label).
3. Exposure: per-candidate hidden outcomes for this pool already exist on `main`. The selector rules below were written before any probe ran and without reading per-candidate states (only per-arm counts and the oracle total were read). This is still adaptive development evidence on an exposed cohort.
4. Runtime nondeterminism (time, randomness, file order) can split one behaviour into several groups. The scorer's fixed seeds (`random.seed(0)`, `np.random.seed(0)`, `TZ=UTC`, `PYTHONHASHSEED=0`) apply; residual splits are reported, not repaired.

**Decision changed by the outcome.**
- Positive (E1 minus S2 identification lower bound above 0; with BigCodeBench/657 unknown in both arms this needs at least two more known wins than known losses): the pool plus E1 becomes the candidate protocol. Next: a separate card for a one-time final100 confirmation of pool + E1 against the strongest fixed reasoning scheme at the same ceiling (owner GPU run; not authorized here).
- Null (bounds include 0): the public examples do not carry enough signal. Next decision goes back to the owner: model-generated tests on the fixed pool (needs the GPU), or external replication of the P0 result.
- Negative (upper bound below 0): E1 is harmful; keep S2 and report.
- No adaptive change of rules, thresholds or tie-breaks after any probe output exists.

**Estimand and metrics.** Primary: paired task-level success difference E1 minus S2 over all 48 tasks, unknowns kept, identification bounds plus the frozen bootstrap (seed 20261018, 10,000 draws, descriptive endpoints). Secondary: E2 minus S2; E1 minus `original`; E1 minus `no_trace`. Exploratory: E1 against the October15 `reserved` arm. Diagnostics: tasks where probes split the pool into more than one behaviour group; tasks with at least one matched expected output; probe statuses; oracle (18/29/1) as the ceiling.

**Dataset and exposure.** BigCodeBench-Hard v0.1.4, revision `298d2cc7b96612e15e47313c3603ee124cee0c1f`, the 48 development IDs in enrollment order. Exposed by four adaptive runs. Final100, MBPP reserve78 and confirmation180 untouched; the workflow projects only development IDs and only the public columns `task_id, libs, complete_prompt, code_prompt, entry_point` (the parent's `project_parquet`), checks each `complete_prompt` SHA256 against `public-portability-review.json` and the projection hash `bf19d6f8…` against the parent manifest. Hidden test columns are never decoded and never reach the probe container.

**Arms.** All selectors choose among the sealed eligible candidates in `pool-manifest.json` (456 calls, 393 unique programs). Duplicated programs count once per call in every group size, as in S2.
- **Probe.** For each unique eligible program, one probe program in the frozen restricted scorer (`bigcode_scoring_runtime.run_program`, unchanged): candidate code plus a generated `TestCases` with one test that runs the task's public docstring examples (doctest parser, original order, one shared namespace copied from the candidate module) under `doctest.DocTestRunner` with `NORMALIZE_WHITESPACE | ELLIPSIS`. Per example it records `match`, `mismatch` (expected output given, not matched), `ran` (no expected output, no exception), `exception` (type name) or `not_reached`, plus a SHA256 of the printed output. The test always ends in one assertion whose message is the JSON record, so the result travels in the evaluator's `raw_details`.
- **E1 (primary).** Per task: (1) keep candidates with the most `match` examples (a missing or unparsable probe counts as −1); (2) among them, group by behaviour signature (status and output hash for every example) and keep the union of the largest groups; (3) apply the S2 rule inside that set (largest normalized-AST cluster, ties to the lowest first call index). With no signal at all, E1 reduces to S2.
- **E2 (secondary, ablation).** Steps 2 and 3 only, over candidates whose probe reported (all candidates if none did): behaviour agreement without expected outputs (an MBR-exec style vote).
- **Anchors.** S2 recomputed from `pool-manifest.json` must equal the sealed S2 decision for all 48 tasks before anything else runs. `original` and `no_trace` from October15; `reserved` from `bigcode-answer-budget-20261015` (exploratory).
- **Outcome join.** The selected program's state is read from the c1 scoring artifacts on `main` (`scoring-artifacts/batch*/scores/task-results.jsonl`, `candidate_states`). A program that scoring never ran is `unknown`. BigCodeBench/657 stays unknown in every arm.

**Freeze boundary.** Card, `configs/iid-evidence.json`, `src/verifier_study/iid_evidence.py`, `scripts/iid_evidence.py`, `docker/iid-evidence/Dockerfile` and the workflow are merged before dispatch; their hashes are recorded in `configs/iid-evidence.json`. Inside the workflow the selection step writes `selector-decisions.json` and its SHA256 before the join step reads any hidden outcome. The probe container gets public examples and candidate code only.

**Resource ceilings.** One dispatch, eight probe jobs (the c1 batch layout, six tasks each), at most 90 probe programs and 2400 driver seconds per job, 55 job-minutes, the scorer's native 240 s per-program limit, `--network none --read-only --cap-drop ALL --memory 3g --cpus 2`, nonroot, no retries. Then one analysis job without Docker or hidden-row access beyond the saved candidate states. Expected under 45 minutes of runner time per job. GPU seconds, model calls and paid API calls: 0.

**Failure handling.** A job that fails or times out leaves its tasks' unprobed candidates at −1 (E1, E2 fall back toward S2 for those tasks); the analysis records which. No second dispatch of the same workflow for this run id once any probe job has started; a dispatch that fails in `prepare` (download, projection or hash checks) produced no evidence and may be fixed and dispatched again, with the failure recorded.

**Result / limitations / next decision.** This card stays frozen; results go to `docs/iid-evidence-results.md` and `runs/bigcode-iid-evidence-20261022/` after the single dispatch, and the decision is read with `iid_evidence.decision` on the primary contrast.

Next authorized action: **merge this card and implementation, then dispatch `iid-evidence.yml` once.**

## Protocol critique (experiment-design review, 2026-10-22)

- Exposure is the main weakness: per-candidate hidden states for this pool are on `main`. The rules were fixed before any probe and without reading those states, and `selector-decisions.json` is written before the join, but a positive result is still development evidence only.
- The examples are a weak and uneven signal (7 of 48 tasks have no expected output; many depend on files, network or randomness). E2 and the diagnostics separate "examples matched" from "candidates merely agreed".
- With one unknown task the positive threshold is two net known wins; the oracle allows at most six. The test is small; a null result is the likely outcome and is informative for choosing between model-generated tests and external replication.
- Implementation checks (CPU, no candidate execution): S2 recomputed from the pool equals the sealed S2 on all 48 tasks; the probe batches cover all 393 unique programs with at most 59 per batch; the synthetic probe harness reproduces match, mismatch, exception, timeout and missing-probe cases; the analysis reproduces the c1 bootstrap math exactly.
