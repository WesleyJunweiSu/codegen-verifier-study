# Answer-budget cost and termination audit

Saved-only audit of the completed October15 experiment on the same48 exposed development tasks. No new model calls or scoring; existing accuracy and unknowns are unchanged.

| Stage/source | Calls | Input tokens | Output tokens | Model seconds | Cap flags | Soft flags | EOS flags | Max allocator GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| no_trace/cached | 33 | 14669 | 15194 | 654.125 | 0 | 0 | 33 | 8.329 |
| no_trace/new | 15 | 5382 | 6326 | 264.517 | 0 | 0 | 15 | 7.711 |
| original/cached | 32 | 14081 | 120876 | 6433.359 | 24 | 0 | 8 | 8.546 |
| original/new | 16 | 5778 | 55818 | 4376.843 | 0 | 12 | 4 | 8.268 |
| reserved_answer/new | 47 | 156805 | 19789 | 4097.016 | 1 | 2 | 44 | 12.865 |
| reserved_reason/new | 48 | 19859 | 140469 | 7247.749 | 38 | 1 | 0 | 8.324 |

| Arm, all shared and new records | Recorded calls | Input tokens | Output tokens | Recorded model seconds |
| --- | ---: | ---: | ---: | ---: |
| original | 48 | 19859 | 176694 | 10810.202 |
| no_trace | 48 | 20051 | 21520 | 918.642 |
| reserved | 95 | 176664 | 160258 | 11344.765 |

Reserved output is160258..161282 tokens including the lost-call bounds, versus21520 no-trace tokens: a7.447..7.495 output-token ratio. Recorded model-call seconds have ratio12.349; this excludes unknown lost-call runtime and mixes cached/new dates and task groups, so it is neither complete runtime nor a causal latency comparison.

Termination flags can overlap. Model seconds sum recorded calls and exclude the lost call's unknown runtime; cached observations are shared evidence, not new replications.

All48 no-trace outputs are at most819 tokens; 0 exceed1024 and 0 reuse the reserved-answer seed. The observed4096 cap was not binding below1024; changing the seed would still create a new stochastic sample, not isolate budget alone.

The16 fresh original calls and32 cached original calls involve different task identities and dates/runtime conditions. Their stop/latency differences do not identify a causal runtime effect. Reserved prefixes and answers are separate stages; repeated input tokens remain charged.

New recorded output:222402; interrupted output bounds:[0, 1024]; all new output bounds:[222402, 223426]. Lost-call input:3610 tokens; its model runtime remains unknown. Cached output:136070 additional shared tokens; excluded parent451 tokens remain charged to the parent.

Original-start to generation-end elapsed time including interruption/recovery is20221.404s, within the frozen28800s absolute budget. This elapsed time is not GPU-active time or Actions billing.

The GPU capacity reference is12227MiB. Allocator maxima are not measurements of physical residency; values above this reference establish neither shared-memory spill nor OOM. No host-memory/driver diagnosis is inferred.

Selected answers remain original12/48, no_trace48/48 and reserved44/48. All48 tasks and prior unknowns remain in the saved per-task table; no task, retry or replacement was selected from these diagnostics.

Next decision: do not prioritize a standalone no_trace1024 cap/seed rerun. A separately frozen saved-prefix versus length-matched filler comparison with a paired empty-trace anchor could probe supplied text; it would not match serial compute or establish faithfulness by itself.
