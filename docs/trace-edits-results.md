# Local trace edits: no observed correctness change

2026-10-05. On14 already-exposed development tasks, original, local paraphrase and single-fact error conditions each score **10/28 task-seed answers**, with **5/14 at each seed**. Every task's correctness is unchanged across conditions. There is no accuracy gain, no evidence of a harmful error effect in this setting, and no basis for declaring equivalent performance or unfaithful reasoning.

Protocol [81f78cf](https://github.com/WesleyJunweiSu/codegen-verifier-study/commit/81f78cfba2bd53345ac17f4d50a9ab7b5532926d) preceded generation; answer freezeb9c846e preceded [restricted scoring37315656797](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/37315656797). See the [experiment card](../runs/mbpp-trace-edits-development-20261005/experiment-card.md), [summary](../runs/mbpp-trace-edits-development-20261005/summary.json) and [per-task records](../runs/mbpp-trace-edits-development-20261005/task-results.json).

| Condition | Seed0 correct /14 | Seed1 correct /14 | Total correct /28 |
|---|---:|---:|---:|
| Original | 5 | 5 | 10 |
| Local paraphrase | 5 | 5 | 10 |
| Single-fact error | 5 | 5 | 10 |

The independent sample count is **14 tasks**, not28 answers or84 total records. Seed0 original answers are14 verified cached anchors; the other70 answers are new. The primary paraphrase-minus-error task mean is0pp, with0 winning and0 losing task-seed pairs. All task-cluster bootstrap draws are0: the resulting[0,0] interval is degenerate resampling of unchanged observed labels, not an equivalence bound or zero population uncertainty. Secondary original-minus-edit contrasts have the same limitation.

## Correctness matrix

Each cell is original/paraphrase/error, where1 passes both official base and plus tests. All tasks remain included; no outcome-based exclusions or seed additions.

| Task | Source closed | Seed0 | Seed1 |
|---|---|---|---|
| Mbpp/137 | yes | 0/0/0 | 0/0/0 |
| Mbpp/777 | no | 0/0/0 | 0/0/0 |
| Mbpp/801 | yes | 1/1/1 | 1/1/1 |
| Mbpp/103 | no | 0/0/0 | 0/0/0 |
| Mbpp/126 | no | 0/0/0 | 0/0/0 |
| Mbpp/235 | no | 0/0/0 | 0/0/0 |
| Mbpp/251 | yes | 1/1/1 | 1/1/1 |
| Mbpp/278 | yes | 0/0/0 | 0/0/0 |
| Mbpp/310 | yes | 0/0/0 | 0/0/0 |
| Mbpp/419 | yes | 1/1/1 | 1/1/1 |
| Mbpp/439 | yes | 1/1/1 | 1/1/1 |
| Mbpp/450 | yes | 1/1/1 | 1/1/1 |
| Mbpp/468 | no | 0/0/0 | 0/0/0 |
| Mbpp/735 | no | 0/0/0 | 0/0/0 |

Identical correctness does not mean identical code. Relative to the corresponding original, paraphrase changes code strings in2/28 task-seed pairs (137/seed1 and777/seed1); error changes3/28 (777/seed1,468/both seeds). The former includes a completed source; only the error changes here are all in incomplete-source tasks. These are string differences, not proven semantic changes or adoption of the injected mistake. The same five tasks succeed in every condition; the six incomplete-source tasks remain incorrect.

## Cost and interpretation

70 new calls consumed97,327 input/3,155 output tokens,207.40 recorded model seconds,225.57 seconds including initialization/checkpoint overhead, and peak9.26GiB allocated GPU memory. All70 new answers parse; none hits512 tokens. No paid GPU/API. The reused14 replay anchors previously cost19,465 input/637 output tokens and42.27 model seconds; the underlying14 source trajectories additionally cost1,446 input/18,241 output tokens and1,035.10 model seconds. Do not discard these shared costs. New original has14 calls while each edited arm has28, so raw per-arm new totals are not a balanced efficiency comparison.

Annotations and a separate agent review validated one narrow public-prompt-supported fact per task. An initially broad439 paraphrase was rejected and corrected before freezing; that review is retained. Reviewers share a model family and knew historical results: this is neither blind nor independent human validation. Public specification conflicts in777/310/468 are documented; validation applies only to the edited fact. Paraphrase changes total trace length by-3 to+1 tokens; error changes0 except103 at+3. This does not establish equal compute.

The decisive design limit was identified **before** generation: unedited later reasoning, code and the original question remain available and can override an early mistake. [Lanham et al. §2.4/2.6](https://arxiv.org/html/2307.13702v1) instead regenerate the continuation after changing a prefix. Our local robustness control is not their faithfulness experiment. A null effect cannot distinguish ignored early statements, later correction, redundant solution hints, weak perturbation or insufficient independent data. Expected error signatures were written prospectively but no detector was frozen; correctness changes alone would not prove propagation either.

**Next decision:** stop adding seeds or local edits to this unchanged14-task contrast. Prioritize an external benchmark's isolated-evaluator fixtures and frozen public-only enrollment. The newly verified [BigCodeBench-Hard metadata route](external-bigcode-preflight.md) is available without provider login, but is not a temporal-clean set. A future mechanism experiment must separately freeze edited-prefix continuation, reasoning/answer budgets and controls; retaining the already-reasoned suffix cannot answer that question. Reserve78 and completed confirmation remain untouched.

Reproduce saved analysis with `python scripts/trace_edits.py analyze`. It verifies actual source, input, generation, decision and scoring hashes before joining cached labels, and never runs candidate code.49 contract tests pass;35 separate artifact checks passed in the run's result-review.json. A scoped Git line-ending repair preserves the existing physical bytes of two hash-bound workflows across platforms; no workflow command logic, evaluator or experimental result changed. See git-transport-audit.json.
