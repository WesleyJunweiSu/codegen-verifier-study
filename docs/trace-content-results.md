# Trace-content development comparison

All48 exposed BigCodeBench-Hard development tasks; Qwen3-4B BF16. Saved-prefix outcomes are reused, while filler and exact-deletion empty controls receive new fixed-seed answer generation. This is adaptive development evidence, not independent confirmation or a pure faithfulness estimate.

| Arm | Success | Failure | Unknown | Full48 accuracy bounds |
| --- | ---: | ---: | ---: | --- |
| saved_prefix | 11 | 34 | 3 | 22.92% to 29.17% |
| filler | 2 | 22 | 24 | 4.17% to 54.17% |
| empty | 2 | 23 | 23 | 4.17% to 52.08% |

## saved_prefix_minus_filler

4 known wins, 2 known losses among 22 observed pairs. Full48 difference identification bounds: -31.25 to 25.00 percentage points; these are not confidence intervals.

Rows are saved-prefix; columns are the control.

| Outcome | Control success | Control failure | Control unknown |
| --- | ---: | ---: | ---: |
| success | 0 | 4 | 7 |
| failure | 2 | 16 | 16 |
| unknown | 0 | 2 | 1 |

## saved_prefix_minus_empty

4 known wins, 2 known losses among 23 observed pairs. Full48 difference identification bounds: -29.17 to 25.00 percentage points; these are not confidence intervals.

Rows are saved-prefix; columns are the control.

| Outcome | Control success | Control failure | Control unknown |
| --- | ---: | ---: | ---: |
| success | 0 | 4 | 7 |
| failure | 2 | 17 | 15 |
| unknown | 0 | 2 | 1 |

**Interrupted generation.** The original session was lost before sealing after 51 saved calls; 1 attempted call lost (output unknown within [0, 1024] tokens) and 44 calls never started. Those controls are unknown, not failures, and were never regenerated or retried under the expired budget. Known-pair counts are therefore small; bounds remain wide.

Frozen task bootstrap:10000 draws, seed20261017. Endpoint intervals in development-analysis.json describe sensitivity; they do not supply missing-at-random estimates or guaranteed coverage.

Old saved-prefix unknowns509(lost answer),1039(child crash),657(invalid reference) remain unknown. Reference657 is not rerun or repaired; new controls remain unknown there. Other new reference failures affect new controls; cached historical outcomes remain unchanged. No anchor was rescored.

New generation:51 calls,22043 output tokens,95830 input tokens,6717.032 recorded model seconds. Cached anchor costs remain separate, including the lost-call0..1024 output-token bound and3610 input tokens. New scoring:78 recorded programs. Parent scoring costs describe its entire comparison and are not billed again.

Saved prefixes may contain code drafts or answer cues; a benefit may come from copying or reusing an answer rather than faithful intermediate reasoning. Filler is repetitive and out of distribution; equal prefill length is not equal serial reasoning compute. Cached anchors and new controls differ in run date. Any observed content contrast needs these alternative explanations and future independent evaluation. Final100/reserve78 remain sealed.

[Scoring workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/39098326687), source `2404e4461d03763a87d6d352671b8cdd9f5d91b3`. Imported raw artifacts and classifications were audited without executing task code on the host.
