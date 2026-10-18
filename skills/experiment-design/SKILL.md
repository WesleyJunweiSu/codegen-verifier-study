---
name: experiment-design
description: Draft a bounded Codegen Verifier experiment card and review its controls, exposure, resources, and recovery semantics. Use before new generation; producing a proposal does not launch a run or reopen a frozen protocol.
---

# Bounded experiment design

Version 2 (2026-10-18). Inherits [codegen-research](../codegen-research/SKILL.md) boundaries. For an already-interrupted run use [interruption-recovery](../interruption-recovery/SKILL.md) instead.

## Inputs

Latest [PROGRESS](../../PROGRESS.md), parent run artifacts, [claim ledger](../../docs/claim-ledger.md), [direction v3](../../docs/research-direction-v3.md), the [program.md](../../program.md) card template and existing `runs/<id>/` conventions. Compare the proposed intervention with a stronger control, more independent tasks, or an external/model replication before adding infrastructure.

## Output: `runs/<new-id>/experiment-card.md` (status `PROPOSAL`)

Every template field, with particular care for:

- Estimand, primary contrast, strongest alternative explanation; the decision changed by positive, null and ambiguous results.
- Fixed task IDs/revision and exposure; independent task count versus repeated seeds or calls.
- Arms, sampling, shared/cache identities and the intended causal distinction; describe bundled changes honestly (re-prefill, RNG reset, template changes are treatment factors).
- Generation, verification, execution, retry and failed-attempt costs; actual versus ceiling-based budget matching.
- Absolute wall deadline, per-call and total ceilings, closing reserve, memory guard, spending cap; **generator built on `BoundedSession` and launched via `scripts/launch_bounded.py`** so interruption is classifiable.
- Allowed edit paths, frozen source/input/model identities, selection seal and scoring boundary; full-cohort failure/unknown handling, paired comparisons, uncertainty, multiplicity, prospective stopping rule.

## Codegen verifier comparisons

Fix the candidate pool first; compare the existing selector, disagreement investigation, shared-error challenge and their combination as resources allow (VeriHarness evidence/resolve/falsify split is the reference design, see [landscape](../../docs/autoresearch-landscape-20261018.md)). Selection and repair are separate arms with separate budgets. Behavioral disagreement is not a correctness label. The inner verifier sees only permitted task/candidate/visible-evidence views, never hidden answers or the research agent's repository context. Development-learned skills and selectors freeze before any eligible final evaluation.

## Exit

Return the card path, a concise protocol critique, unresolved prerequisites and the next authorized action: `READY_FOR_FREEZE`, `NEEDS_REVISION`, or `BLOCKED_DEPENDENCY`. None of these is execution permission or scientific success. Never substitute simulated numbers for results; never turn a missing-result investigation into a sweep.
