# Saved-only answer-budget cost and stopping audit

2026-10-16. Parent: bigcode-answer-budget-20261015, completed and immutable. Source commit a009342bcd2caa002c843ea460fe9744fa38ec0b.

Question: does the observed answer-delivery gain justify another cap/seed run, or do the existing stopping and cost records point to a more discriminating content control? This is a post-hoc diagnostic, not a new independent accuracy test or an attempt to optimize the already exposed labels.

Initial exploration is disclosed in manifest.json: every existing native no-trace output is <=819 tokens; 12 of16 fresh original-thinking calls hit the soft wall deadline; the reserved answer-stage allocator peak is13813837824 bytes. These observations motivated this audit and are not presented as preregistered predictions.

Use all48 fixed development tasks, all65 cached and126 recorded new calls, plus the one interrupted call with3610 attempted input tokens and unknown output in[0,1024]. Preserve all costs, including truncated/failed output and cache costs. Record total and arm/stage/source counts, input/output tokens, terminal/EOS/cap/soft-wall flags, elapsed model seconds, allocator peaks and selection reasons. Grouping by cached/fresh changes both tasks and run conditions; neither comparison isolates a date, hardware or latency effect. No outcome-based subgroup exclusion or rerun.

Source hashes and source-commit bytes must match before analysis. Source freeze precedes execution of this audit. Output summary.json, by-task.json and docs/answer-budget-cost-audit.md from saved JSON only. No model, candidate/reference/test execution, new dataset read, API generation, scoring dispatch or protected-set access. Cost ceilings for every such operation are zero. Existing48 development labels may support checking unchanged counts, but no new scientific accuracy score is produced.

Torch peak allocated bytes are an allocator statistic, not directly measured physical VRAM residency. A value above nvidia-smi device total does not establish paging, an OOM, the cause of slowdown or any code error. The endpoint comparisons are maximum-token policies with wall stops; observed durations across cache dates and task cohorts are not randomized latency measurements. Keep exact interrupted runtime unknown.

Decision: prefer a future paired saved-prefix versus filler comparison with an exact-deletion empty anchor over a standalone1024cap/seed repeat if the no-trace cap is unexercised. That future two-control experiment remains a proposal requiring its own input/source/budget freeze and review. A filler prefill is not serial decoding, and its distribution shift must remain explicit. Do not launch it as part of this zero-cost audit. Final100/reserve78/completed confirmation remain untouched.

Review uses another model agent on the same records, not independent human peer review. Recompute arithmetic from the immutable rows and verify full task/arm coverage. Preserve the parent success/failure/unknown counts without treating diagnostic qualification or lower token cost as an accuracy improvement.
