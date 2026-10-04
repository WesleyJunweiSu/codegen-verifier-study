# Experiment card: paired trace replay

Frozen2026-10-04 before generation; parent codeb8c5299, parent runmbpp-matched-budget-development-20260915. Full method and decision rationale: [trace-replay-pilot](../../docs/trace-replay-pilot.md). Machine protocol: plan.json, inputs.json, configs/trace-replay-development.json.

- Question: does observed reasoning context improve fixed-budget answers relative to equally long filler context? Alternative: formatting/distribution shift, answer hints or forced closure explain differences rather than faithful reasoning.
- Primary: paired correctness observed_trace minus filler_trace on all14 public-triggered development tasks. Secondary no_trace and half_trace; report8 completed/6 incomplete source strata. Same task seed, fixed512 answer cap,T0.6,p0.95,k20; rotated arm order. No new task exposure and no success-based enrollment.
- Controls: exact token-ID lengths, first closing-delimiter boundary, source final answer excluded, common forced-answer boundary. Actual local template leaves think opening to generation; remove one source opening and restore it in all arms, including no-trace.
- Shared cost:14 source trajectories18241 output tokens; no baseline outcome reused as a new treatment measurement. Exact task/index/seed/input hash resumption. All56 new outputs required before scoring; no outcome-based early stopping or selector.
- Ceilings:56 calls,28672 output tokens,3600 generation seconds,9216MiB free GPU, local BF16, zero paid spend. In-process hard deadline and active-call marker; unknown interrupted cost cannot be retried automatically.
- Cheap checks:46 contract tests pass; CPU preparation validates all source hashes, pinned packages/tokenizer,14 development IDs, text round-trip, completion strata and exact input counts. Two CPU preparation errors and fixes preserved in preflight-note.json. Zero model calls before freeze.
- Scoring: predetermined arm-to-index decisions frozen and pushed before existing restricted Docker scorer accesses official tests. No visible-selection stage needed because every arm is scored directly. Candidate code never executed on host.
- Uncertainty: paired wins/losses,10000 task-bootstrap draws; exploratory n14, constant differences yield degenerate intervals, not equivalence. Positive suggests further controlled context interventions; null/mixed remains inconclusive. Neither outcome authorizes reserve or establishes CoT faithfulness.
- Allowed new files: trace-replay script/module/config/test, run artifacts, documentation; workflow allowlist addition only. Historical bound source/evaluator logic unchanged.
- Result: pending. Error injection and validated paraphrase remain future interventions, not completed arms.
