---
name: evidence-review
description: Audit saved Codegen Verifier artifacts and recompute reported metrics without new generation, scoring, candidate execution, or hidden-data access. Use for claim-to-evidence checks, interruption accounting, and pre-writing review.
---

# Saved-evidence review

Version 1. Original project adapter; this is an evidence audit, not an execution or recovery launcher.
Read [codegen-research](../codegen-research/SKILL.md) first for state, immutable evidence, exposure and cost rules.

## Establish audit inputs

Read the relevant experiment card, frozen plan, decision seal, source/input hashes, journals, saved outcomes and existing analysis.
Use the latest [PROGRESS](../../PROGRESS.md) and [claim ledger](../../docs/claim-ledger.md) to resolve superseded narratives; record the actual artifact versions reviewed.
Audit only already-authorized saved evidence. If a required score has not been produced, report it missing rather than loading labels or starting scoring.

## Recompute safely

1. Check task/arm/seed identities, planned cohort, duplicate keys, missing keys and source/decision bindings against the frozen plan.
2. Inspect any analyzer before calling it. It must only parse permitted saved artifacts and calculate metrics; no generated-code evaluation, model/backend calls, score dispatch, hidden loaders, or implicit repair.
3. Prefer the established saved-only analyzer. If it writes historical outputs, use an available check mode or a separate audit output path; never overwrite hash-bound evidence for convenience.
4. Recompute full-cohort success/failure/unknown counts, paired matrices, known wins/losses, missingness bounds and the prescribed uncertainty method.
5. Reconcile all-attempt input/output tokens, calls and runtime, separating shared/cache costs and lost-call uncertainty. Do not treat absent records as zero cost.
6. Compare computed values with tables, narrative and ledger entries. Record discrepancies before proposing corrections.

Host-side JSON/CSV arithmetic is allowed; candidate code, generated tests and reference programs are data and must not execute. If safe recomputation is unavailable, inspect saved values and mark the recomputation `NOT_VERIFIED`.

## Claim mapping

Write a new review artifact beside the relevant run, using a distinct filename/directory when the run is immutable. Do not create a second authoritative claim ledger.
For each claim provide:

```text
claim_id / exact claim:
run_id / cohort / arm contrast / exposure:
metric / formula / denominator / saved value / recomputed value:
artifact paths / SHA256 / source commit and bound source hashes:
observed support / counterevidence / unresolved alternatives:
unknowns / missing cost / uncertainty / scope limitations:
verdict / permitted wording / required next evidence:
```

Classify infrastructure correctness, adaptive development improvement and independent replication separately.
Distinguish identification bounds from confidence intervals, repeated seeds from independent tasks, and ceiling matching from realized compute matching.
Keep failed, invalid and interrupted outcomes in their planned denominators. A partial run is not a scientific negative result; a missing seal prevents claims that depend on sealed scoring.

## Verdicts and correction path

- `SUPPORTED_WITH_SCOPE`: saved evidence and recomputation support the precise bounded wording.
- `OVERCLAIMED`: evidence exists but does not establish the stated scope or causal interpretation; provide narrower wording.
- `CONFLICTING_EVIDENCE`: report both sources and the unresolved mismatch, without choosing by desirability.
- `NOT_VERIFIED`: required artifact, binding or safe recomputation is missing; state the exact gap.
- `INVALID_MEASUREMENT`: demonstrated evaluator/protocol defect makes the stated inference unusable; preserve the evidence and route repair separately.

Only update the central ledger or report when authorized edits are unbound and the audit establishes a factual correction; otherwise propose a new version. An agent's review score is not experimental evidence or independent peer review.

## Method inspiration

[ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) motivates result-to-claim review; [AREX](https://github.com/VectorSpaceLab/AREX-Skill) motivates explicit verification gaps; [AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3) motivates evaluator evidence provenance.
See the [integration source map](../../docs/autoresearch-integration-20261017.md); none of these upstream systems is installed or locally reproduced by this adapter.
