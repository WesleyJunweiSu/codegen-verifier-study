---
name: evidence-review
description: Audit saved Codegen Verifier artifacts and recompute reported metrics without new generation, scoring, candidate execution, or hidden-data access. Use for claim-to-evidence checks, interruption accounting, and pre-writing review.
---

# Saved-evidence review

Version 2 (2026-10-18). Inherits [codegen-research](../codegen-research/SKILL.md) boundaries. An evidence audit, not an execution or recovery launcher.

## Inputs

Experiment card, frozen plan, decision seal, source/input hashes, journals, saved outcomes, existing analysis; the latest [PROGRESS](../../PROGRESS.md) and [claim ledger](../../docs/claim-ledger.md) to resolve superseded narratives. Record the artifact versions reviewed. If a score has not been produced, report it missing; never load labels or start scoring.

## Recompute

```
python -B scripts/run_state.py classify <run_id>     # journals -> complete / lost / never-started, costs, hashes
python -B scripts/analyze_<run>.py --help             # established saved-only analyzers; inspect before running
```

1. Check task/arm/seed identities, cohort, duplicate and missing keys, source/decision bindings against the plan.
2. Inspect any analyzer before calling it: only permitted saved artifacts, no execution, no model/backend, no dispatch, no hidden loader, no implicit repair. If it writes historical outputs, use a check mode or a separate audit path.
3. Recompute full-cohort S/F/U counts, paired matrices, known wins/losses, missingness bounds and the prescribed uncertainty method (`verifier_study.trace_content_scoring.aggregate` style).
4. Reconcile all-attempt tokens, calls and runtime; separate shared/cache costs and lost-call uncertainty. Absent records are not zero cost.
5. Compare with tables, narrative and ledger; record discrepancies before proposing corrections. Host JSON arithmetic is allowed; candidate code, tests and references are data and never execute. If safe recomputation is unavailable, mark `NOT_VERIFIED`.

## Claim mapping (new file beside the run)

```text
claim_id / exact claim:
run_id / cohort / arm contrast / exposure:
metric / formula / denominator / saved value / recomputed value:
artifact paths / SHA256 / source commit and bound hashes:
observed support / counterevidence / unresolved alternatives:
unknowns / missing cost / uncertainty / scope limitations:
verdict / permitted wording / required next evidence:
```

Classify infrastructure correctness, adaptive development improvement and independent replication separately. Verdicts: `SUPPORTED_WITH_SCOPE`, `OVERCLAIMED` (give narrower wording), `CONFLICTING_EVIDENCE`, `NOT_VERIFIED`, `INVALID_MEASUREMENT` (preserve evidence, route repair separately). Update the central ledger only for an unbound, factual correction; otherwise propose a new version. Evaluator-computed values and candidate self-reports stay separate (AI-Scientist-v3 evidence contract); see the [landscape](../../docs/autoresearch-landscape-20261018.md).
