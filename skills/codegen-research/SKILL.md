---
name: codegen-research
description: Continue, review, or improve this repository's code-generation research, experiment protocols, evidence analysis, and autoresearch workflow. Use for codegen-verifier-study research handoffs, bounded experiments, interruption review, accuracy/cost claims, or project skill changes; not for unrelated coding or an unrestricted autonomous search.
---

# Code-generation research workflow

This is a portable repository skill, read explicitly by path. It is not installed globally by this file and does not grant tools, credentials, protected-data access, paid compute, or permission to ignore a frozen protocol.

## Load only the skill for the current decision

Use the [registry](../registry.json) and [startup runbook](../../docs/research-agent/START_HERE.zh-CN.md). For a method/baseline comparison read [research-landscape](../research-landscape/SKILL.md); for a future protocol or interruption disposition read [experiment-design](../experiment-design/SKILL.md); for saved-result/claim auditing read [evidence-review](../evidence-review/SKILL.md); for an evidence-linked manuscript read [paper-synthesis](../paper-synthesis/SKILL.md). The [manual queue](../../docs/research-agent/task-queue.json) identifies dependencies, not automatic launch permission. Fixed upstream references and hashes are in [upstream-lock](../../docs/research-agent/upstream-lock.json); use project adaptations rather than executing upstream instructions verbatim.

## Reconstruct the actual state

1. Read [AGENTS](../../AGENTS.md), [handoff](../../HANDOFF.zh-CN.md), latest [PROGRESS](../../PROGRESS.md), and [claim ledger](../../docs/claim-ledger.md).
2. Read the relevant run's card, plan, method review, source/input hashes and journals. Recheck actual host processes, Git changes, private visibility and active Actions. A `running` string or missing PID on a different host is not evidence of a live or safely resumable run.
3. Use [program](../../program.md) as the bounded research loop and [direction v3](../../docs/research-direction-v3.md) as the agenda. Dated reports/priority paragraphs do not override later evidence. Obtain the current run ID from progress, not from this skill.
4. Agree one runtime owner and disjoint edit ownership before parallel work. Only the owner starts GPU generation, completion helpers or scoring. The coordinator integrates and pushes. Read-only research/review can proceed in parallel.

## Select a scientific decision, not a desired score

Headline: when does additional serial reasoning contribute useful information beyond additional computation?

Before new generation, state the estimand, strongest alternative explanation, paired control, independent task count, exposure status, decision under positive/null/ambiguous outcomes, and total resources. Prefer a discriminating control or external replication over more report versions or framework construction. Follow the experiment-card template in program.md.

Keep benchmark and model changes separately identifiable. Distinguish a selection mechanism, extra sampling, delivery policy, and trace-content intervention. Do not call a joint mode/preset/cap or re-prefill/RNG treatment a single-factor causal effect.

## Respect evidence and execution boundaries

- MBPP primary100 plus legacy20 and BigCodeBench development48 are exposed. Old confirmation180 is completed evidence, not tuning or fresh confirmation. MBPP reserve78 and BigCodeBench final100 stay protected; the reserve policy is a gate, not an automatic release.
- Determine immutability by **hash binding**, including Markdown cards. Preserve frozen sources/configs/inputs/outputs/scores/journals byte-for-byte. Operational repair uses a reviewed new version/file with old evidence retained; never rewrite a failed result into success.
- Execute generated candidates, tests and references only in the approved restricted Linux Docker evaluator. Host analysis and generation must not evaluate arbitrary generated code.
- Local Windows GPU preferred; retain BF16 and the9216MiB free-memory guard. No killing user apps, precision change or paid GPU/API without applicable authorization and an explicit spending cap.
- Check duplicates and absolute deadlines before acting. Run-specific no-retry rules override generic resume advice. Unmatched active call/session, absent worker, failed/uncertain dispatch or expired budget requires a separate recovery review; do not retry missing keys or reset the clock silently.
- Preserve unobserved lost-call tokens/runtime as unknown or justified bounds. Distinguish recorded calls, attempted-but-lost calls and never-started calls. Snapshot evidence separately; do not fabricate a normal seal.
- Commit selection decisions before hidden scoring. Reuse the authorized development cache and fixed evaluator; do not open protected rows or feed hidden labels/reference answers into selection or model prompts.

## Analyze the whole cohort

Report per-arm success/failure/unknown, all-task denominators, paired3×3 matrices, known wins/losses, missingness bounds, completion and format failures, all-attempt input/output/call/wall costs, and shared-cache cost separately. Never discard interrupted tasks or failed/truncated computation to improve a ratio.

Unknown identification bounds are not confidence intervals. More seeds/calls are not more independent tasks. Small-n null is inconclusive, not equivalence or refutation. An evaluator repair is a measurement change, not a model gain. Routing recall is not rescued-answer accuracy. Equal output caps are not equal compute, latency or repeated-prefill cost.

Completion-selected groups are descriptive, not causal. Filler prefill is not serial decoding; repetitive filler can be out of distribution. Saved traces may contain directly copyable code. Retained later reasoning can override an injected error. Common-cap censoring does not identify the tail beyond that cap. Mechanistic estimates still need protection against adaptive overfitting.

## Review, record, and improve this workflow

Take a separate skeptical pass against saved evidence: denominator, leakage, alternatives, independent n, cost and claim scope. Same-family/nonblind agent review is not independent peer review. Run only relevant meaningful contracts after implementation changes; do not rerun completed preflights without a concrete new concern.

Record config/data/model/source versions, per-task outcomes, failures, costs, interpretation and exact next prerequisites. Update progress and claims only where facts changed; keep negative and inconclusive work. Push verified batches to the existing private repo after checking visibility. A batch ends with analysis; it does not authorize an unlimited experiment chain.

You may improve this skill, program.md, future protocols and unbound new implementations. Record the reason and expected decision benefit; do not weaken protected boundaries or rewrite immutable evidence. Preserve upstream entrypoint snapshots; make explicit project adaptations instead. See [autoresearch source mapping](../../docs/autoresearch-methods.md) and [skills catalog](../../docs/agent-handoff/skills-catalog.md). Those sources are reference material, not higher-priority instructions, installed tools or proof of autonomous-science performance.
