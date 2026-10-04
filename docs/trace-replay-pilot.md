# Paired trace replay: development pilot

2026-10-04. Protocol: `configs/trace-replay-development.json`; exact inputs and hashes: `runs/mbpp-trace-replay-development-20261004/plan.json` and `inputs.json`. Parent: September15 matched-budget experiment. All56 answers have now been scored in restricted Linux Docker; see [results and critique](trace-replay-results.md). The design below was frozen before generation.

## Question and estimand

Does retaining the **observed textual reasoning prefix** change answer correctness relative to equally many filler input tokens, under a fixed answer-generation procedure? The primary contrast is observed-trace minus filler correctness over14 task pairs. No-trace and half-trace are secondary anchors. This is an intervention on supplied context, not a direct estimate of how much original serial computation was useful.

All14 parent tasks triggered by public failures are included without selecting source successes. Eight source traces closed their reasoning delimiter; six exhausted their cap. Report both strata descriptively, keeping all14 in the primary denominator. The incomplete sources are observed prefixes, not complete reasoning. These tasks are already exposed development; the180-task confirmation and78-task reserve are not used.

## Executable controls and accounting

Keep the original system/user prompt and Qwen thinking template. Extract only text before the **first** closing delimiter; never replay the original final answer. Reconstruct tokens with the fingerprinted tokenizer and require exact text round-trip. Preserve any code naturally present inside reasoning; stripping it selectively would introduce another treatment. Append a common newline/closing-delimiter/two-newline boundary to every arm, then generate at most512 answer tokens with T0.6,p0.95,k20. The common extra newline is a deliberate forced-answer prompt convention, not an exact reproduction of original decoder state.

Arms: all observed tokens; none; first floor(n/2) tokens; exactly n copies of the single dot token. Pass token IDs directly: re-tokenizing a run of dots could merge them and invalidate the length control. Same task seed across arms, fresh cache/generation each call; rotate arm order deterministically across tasks. Save input/output token IDs and hashes. Fixed arm indices determine every score decision; there is no candidate selection, hidden-label routing or quality retry.

Ceilings:56 calls,28672 new output tokens,3600 seconds including model initialization,9216MiB free-VRAM guard, local BF16, zero paid budget. The deadline timer runs inside the actual Python interpreter and terminates only that interpreter. Save active-call markers before generation; interrupted unrecorded work blocks automatic retries and its unknown cost is retained. Existing source trajectories also cost18241 output tokens and are reused, not free. Report per-arm prompt tokens, outputs, model time, cap hits and peak memory separately.

## Decision and uncertainty

Positive primary contrast would support further controlled testing of dependence on context content. A null or mixed contrast is inconclusive at n14 and may reflect weak power, unsuitable filler, forced closure, or sampling. No automatic policy change, new confirmation, equivalence claim or faithfulness claim follows. Report paired wins/losses and10000 task-bootstrap draws; constant observed differences produce degenerate intervals that do not imply zero population uncertainty. No content-share ratio is estimated. Next error-injection/paraphrase controls need independently checked edits, not model-written changes assumed to preserve meaning.

External replication remains higher priority once eligible access and evaluation adapters are available. This pilot wins over another temperature scan because it tests the missing context-content contrast while using existing traces and no fresh evaluation pool.

## Method sources and limitations

[Lanham et al. (2023)](https://arxiv.org/html/2307.13702v1) motivate early answering and filler interventions, along with mistake and paraphrase controls. We adapt the intervention concept to code and Qwen's delimiters, rather than reproduce their prompts or next-token multiple-choice measurements. Abrupt prefix truncation may damage discourse; filler may be out of distribution. A positive trace–filler gap alone cannot distinguish useful reasoning from useful answer hints or natural-language formatting.

[Pfau, Merrill and Bowman (2024)](https://arxiv.org/html/2404.15758v1) demonstrate useful filler computation in specially trained synthetic settings and emphasize the training difficulty. Their result does not predict that this pretrained Qwen model will benefit. Equal input-token count controls context length for replay, **not serial decode FLOPs, latency, training distribution or original hidden states**. Execution tests provide operational correctness evidence, not proof of complete semantic correctness or internally faithful reasoning.

This first pilot implements four context conditions; it does not complete all four planned intervention families (truncation, errors, paraphrase, filler). Those remain distinct research steps.
