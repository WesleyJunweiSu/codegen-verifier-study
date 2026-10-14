# External development result: answer completion limits the reasoning pipeline

2026-10-14. Qwen3-4B BF16, BigCodeBench-Hard v0.1.4, fixed48 development IDs. This is an incomplete budgeted development comparison, not external confirmation of the earlier MBPP gain.

The frozen two-hour generation budget ended normally after66 calls on33 tasks. Reasoning produced8 eligible selected answers; nonthinking produced33. After four isolated scoring batches, reasoning has3 known successes and nonthinking9. Neither the positive MBPP effect nor a content-versus-compute mechanism is established here. The shared global time ceiling left15 tasks without generation and prevented all later iid sampling rounds.

## Results with all48 tasks retained

| Outcome | Reasoning | Nonthinking iid arm |
|---|---:|---:|
| Known success | 3 | 9 |
| Known failure | 29 | 23 |
| Unknown: generation absent | 15 | 15 |
| Unknown: invalid reference | 1 | 1 |
| Full-cohort accuracy identification bounds | 6.25–39.58% | 18.75–52.08% |

There is no identified full48 accuracy point estimate. The paired difference identification bounds are **[-45.83,+20.83] percentage points**, not a confidence interval. Prespecified bootstrap endpoint sensitivity is saved in `development-analysis.json`; it does not resolve missingness or provide a coverage-guaranteed interval for the treatment effect.

| Paired outcome | Tasks |
|---|---:|
| Both correct | 1 |
| Reasoning correct, iid incorrect | 2 |
| Reasoning incorrect, iid correct | 8 |
| Both incorrect | 21 |
| Both unknown | 16 |

The32 known pairs descriptively yield3/32 versus9/32 and2 wins/8 losses. This observed subset is not a substitute for the48-task estimand. Do not present the sample difference as a general rejection of reasoning, or label the unfinished iid pool as a completed best-of-N control.

## Completion and cost

| Measurement | Reasoning | Nonthinking |
|---|---:|---:|
| Calls | 33 | 33 |
| Input tokens | 14,537 | 14,669 |
| Output tokens | 121,327 | 15,194 |
| Generation call wall seconds | 6,452.906 | 654.125 |
| Eligible selected answers | 8 | 33 |
| Calls reaching output cap | 24 | 0 |

Total session7198.047s includes loading/overhead; total output136521tokens. Realized output-token ratio is7.985x and generation-call time ratio9.865x. Equal configured output ceilings did not produce equal compute or completed sampling pools. No later generation is allowed under the existing seal.

Of33 reasoning calls,22 never closed the thinking delimiter. Eleven closed it, but3 were rejected by the fixed first-fence format gate. The22 unfinished calls consumed86467tokens:21 known failures through missing selection and1 unknown reference case. The11 closed calls consumed34860tokens and produced3 successes/8 failures. These are post-generation descriptive groups, not randomized completion effects. All costs remain charged; no free removal of unfinished attempts or guaranteed speedup.

BigCodeBench/657's reference returned raw fail with `function() argument 'code' must be code, not str`, no observed suite, normal child termination. Its exact cause is unresolved; both arms remain unknown. The other47 references passed. We did not repair the reference, drop the task, alter the evaluator or retry scoring to improve results.

## Execution and evidence

Generation/selection seal verified and committed before any hidden projection. Source release7ba3bbf, payload/dispatch commitfa0ed8e, workflow38569088720. Four fixed12-task batches completed on their first attempt,88 program evaluations,386.461s combined scoring driver time. Summed build391s/container388s/job-step spans803s are across concurrent jobs, not elapsed time or billed minutes. GitHub billing was not measured; no paid GPU/API was used.

Runtime remained nonroot, read-only, network-disabled,2CPU/3GiB/128PIDs, with original native240s/outer255s program limits and the documented child-status adaptation.152 raw archive files were verified byte-for-byte; task classifications, separate program journals, source identity, package pins and full-denominator aggregate were checked. Review was by the same agent, nonblind; no independent peer-review or adversarial-tamper-resistance claim.

Only48 development rows were logically projected. Arrow can transiently decode other rows in shared physical pages; no final rows were returned, inspected, serialized or scored. Final100, reserve78 and old confirmation were not used. All48 development tasks are now exposed development evidence, including the15 without generations; later interventions here must be labeled adaptive. The2024 benchmark is not claimed contamination-free.

Saved records: `runs/bigcode-budget-development-20261010/development-task-matrix.json`, `development-analysis.json`, `generation-summary.json`, `result-audit.json`, `scoring-cost.json`, and `scoring-batch-0` through `scoring-batch-3`. Recompute the saved-only analysis with `python scripts/analyze_bigcode_development.py`; this never executes benchmark programs.

## Decision for the next experiment

Do not rerun this generation or any scoring batch. The next experimental variable should address delivery of an answer within a fixed total allowance: prospectively reserve an explicit answer budget after a bounded reasoning prefix, retain the original and no-trace controls, and use the same complete48 development enrollment without selecting tasks by success. This is a proposed intervention, not yet a frozen or executed protocol. Forced closure alone is not known to improve correctness: the earlier MBPP replay rescued0/6 incomplete sources.

Before launching that experiment, allocate enough bounded local generation time to finish every planned arm and the intended iid control, using this run's observed throughput and input overhead. Reusing already exposed tasks is acceptable development; the protected pools remain closed. A positive outcome would justify later external confirmation planning, not retroactive rewriting of this result. Existing scorer infrastructure is sufficient for the next model intervention; another synthetic preflight cycle is not the priority.
