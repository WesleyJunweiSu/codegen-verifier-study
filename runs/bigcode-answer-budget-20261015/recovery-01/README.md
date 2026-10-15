# Reviewed recovery after host restart

2026-10-15. The user explicitly requested checkpoint continuation, completed scoring, accuracy/matrix comparison and a push to the existing private repository.

At 15:05 UTC, process20312 was absent and Windows reported its most recent boot at14:58:12 UTC. The original run has31 durable calls,54,464 observed output tokens and an unmatched before-call journal for call32, BigCodeBench/509 reserved_answer. There is no normal session end, seal or failure record. A host restart is observed; exact termination cause/time and unpersisted output are unknown. Do not infer an exact crash time from the last saved record.

All original artifacts remain byte-identical, including stale active/lock/session journals. Their historical presence is explicitly bound by recovery-review.json, rather than silently deleted. Only recovery-01 journals indicate live recovery status. The immutable original plan and source are not edited.

This is one reviewed operational deviation from one session to two, not an automatic retry or a new scientific condition. Skip only original schedule index31 permanently. Its attempted input3610 is charged; lost output lies in[0,1024], and lost execution time is unknown. No empty output is fabricated. BigCodeBench/509 reserved remains unselected/incomplete/unknown. Continue only the95 calls that never started, preserving their order, seeds, inputs, caps, sampling, model/BF16 and9216MiB guard. Attempt ceiling remains127; observed completed-record ceiling126. Reserve1024 tokens from the original323584 output ceiling for the lost call. Existing65 cache records are unchanged.

The original absolute deadline remains2026-10-15T21:08:32.140130+00:00. All interruption, downtime, review and reload time counts against it. No new8h budget. Timers bound model generation; postprocessing/seal time is recorded separately from generation_finished_utc. No paid GPU/API. Another interruption requires a new explicit recovery review, never an automatic restart.

After completion or the original deadline, selections contain all48 tasks x3 arms. The local pinned tokenizer replays the persisted records into the selection audit; a CPU-only seal verifier binds original/recovery artifacts before any hidden-score cache export. Original frozen evaluator, four12-task batches,192program/13200s scoring ceiling and one attempt remain unchanged. No final100/reserve78/confirmation exposure. No accuracy claim before actual isolated scoring.

Review was assisted by another model agent examining the same repository; this is not independent human peer review. Required tests cover exact missing key, preservation of all144 decisions, continued schedule/order, loss accounting and refusal to delete another slot. The user requested completion, not a guaranteed positive result.
