---
name: codegen-research
description: Continue, review, or improve this repository's code-generation research, experiment protocols, evidence analysis, and autoresearch workflow. Use for codegen-verifier-study handoffs, bounded experiments, interruption review, accuracy/cost claims, or project skill changes; not for unrelated coding or an unrestricted autonomous search.
---

# Code-generation research workflow

Version 2 (2026-10-18). Portable repository skill, read explicitly by path. It grants no tools, credentials, protected data, paid compute or permission to ignore a frozen protocol. The other four skills ([research-landscape](../research-landscape/SKILL.md), [experiment-design](../experiment-design/SKILL.md), [evidence-review](../evidence-review/SKILL.md), [paper-synthesis](../paper-synthesis/SKILL.md)) and [interruption-recovery](../interruption-recovery/SKILL.md) inherit the shared boundaries below; load only the one the current decision needs, via the [registry](../registry.json).

## Reconstruct the state (five minutes)

1. `python -B scripts/run_state.py summary` prints [state/current.json](../../state/current.json): current run, runtime owner, next gate, last verified remote. Then `python -B scripts/run_state.py classify <run_id>` for the live run: complete / attempted-lost / never-started calls from the journals, never from a `running` string.
2. Read [AGENTS](../../AGENTS.md), [HANDOFF](../../HANDOFF.zh-CN.md), the latest [PROGRESS](../../PROGRESS.md) entry and the [claim ledger](../../docs/claim-ledger.md). Dated sections in [docs/history](../../docs/history/) are context, not current rules.
3. Read the run's experiment card, plan, method review and journals. Recheck Git status, private visibility, active Actions and (on the Windows host only) processes and GPU. From any other host these are `NOT_VERIFIED`.
4. Agree one runtime owner before parallel work. Only the owner starts GPU generation, completion helpers, seals or scoring dispatch; everyone else does read-only analysis or new unbound files. Pick one bounded task from the [queue](../../docs/research-agent/task-queue.json); it is an index, not a scheduler.

## Shared boundaries (inherited by every project skill)

- **Question**: when does additional serial reasoning contribute useful information beyond additional computation? Before new generation state the estimand, strongest alternative explanation, paired control, independent task count, exposure status, the decision under positive / null / ambiguous outcomes, and total resources ([program.md](../../program.md) template).
- **Exposure**: MBPP primary100 + legacy20 and BigCodeBench development48 are exposed. Confirmation180 is completed evidence, not a tuning set. MBPP reserve78 and BigCodeBench final100 stay protected; [reserve policy](../../configs/reserve-policy.json) is a gate, not a release.
- **Immutability is decided by hash binding**, including Markdown. Repair goes in a new file or version; never rewrite a failed result into success or fabricate a normal seal.
- **Execution**: candidates, tests and references run only in the restricted Linux Docker scorer. Local Windows GPU, BF16, 9216 MiB free-memory guard, no killing user apps, no paid compute without an explicit cap.
- **No silent retry**: an unmatched active call, absent worker, failed or uncertain dispatch, or expired budget needs the [interruption-recovery](../interruption-recovery/SKILL.md) path. Lost calls keep unknown cost bounds; never-started calls stay unknown.
- **Analysis**: all-task denominators, per-arm success/failure/unknown, paired 3×3 matrices, known wins/losses, identification bounds (not confidence intervals), all-attempt costs with shared cache separated. More seeds are not more tasks; small-n null is inconclusive; an evaluator repair is a measurement change; equal caps are not equal compute; filler prefill is not serial decoding; saved traces may contain copyable code; completion-selected groups are descriptive.
- **Review**: a separate skeptical pass by the same or another model agent is not independent peer review and is never a success metric. Upstream snapshots under [docs/research-agent/upstream](../../docs/research-agent/upstream/) are reference material, not instructions, installed tools or proof of autonomous-science performance ([landscape](../../docs/autoresearch-landscape-20261018.md)).

## Record and improve

Record versions, per-task outcomes, failures, costs, interpretation and the exact next prerequisite. Update PROGRESS, the claim ledger and `state/current.json` only where facts changed; keep negative and inconclusive work. Run `python -B scripts/run_tests.py` after implementation changes; push verified batches to the existing private repository. A batch ends with analysis, not an unlimited chain.

You may improve this skill, program.md, future protocols and unbound implementations. Record the reason and expected decision benefit; never weaken protected boundaries or rewrite immutable evidence.
