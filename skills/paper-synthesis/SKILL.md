---
name: paper-synthesis
description: Draft or revise Codegen Verifier paper sections from audited experiment artifacts and the claim ledger. Use for methods, results, related-work positioning, limitations, and research-gap planning; not to invent missing results or imply conference acceptance.
---

# Evidence-bound paper synthesis

Version 2 (2026-10-18). Inherits [codegen-research](../codegen-research/SKILL.md) boundaries. Writing quality never upgrades evidence strength.

## Inputs

[Claim ledger](../../docs/claim-ledger.md), latest [PROGRESS](../../PROGRESS.md), audited per-run results and protocols, the current method comparison from [research-landscape](../research-landscape/SKILL.md). If evidence review is missing or a numerical discrepancy remains, run [evidence-review](../evidence-review/SKILL.md) first. Older reports are historical sources; a stale status never outranks later artifacts. Use the user's requested format; otherwise follow `reports/` conventions.

## Build the argument

1. State the scientific question and the precise gap relative to the nearest code-generation methods (execution agreement, independent sampling, test generation, self-repair, trace intervention, agentic verification).
2. Map each contribution to a ledger claim, run, control and scope; unsupported contributions become research questions.
3. Describe methods from versioned code and frozen protocols, including selection, fallback, parsing, runtime and evaluator behavior that can change conclusions.
4. Build tables from audited outputs: all arms, full-cohort denominators, unknowns, paired comparisons, failed-attempt costs. Use `NOT MEASURED` / `NOT VERIFIED`, never plausible placeholders.
5. Argue against the strongest alternative explanation; keep negative and inconclusive findings that constrain the argument.
6. List limitations and the smallest missing experiment that could change the conclusion; a writing pass does not authorize it.

Cite primary papers and official implementations; verify bibliographic fields and publication status (ARIS citation-audit / integrity-forensics ideas, see the [landscape](../../docs/autoresearch-landscape-20261018.md)). Distinguish using a tool, reproducing a method, and transferring a principle. A collection of agents/skills is engineering integration, not algorithmic novelty, unless a method-level distinction is supported.

## Deliverable

The draft plus a traceability table: each substantive sentence/row → ledger claim, run id, artifact, source version; cohort/exposure and whether the result is original confirmation, adaptive development, diagnostic or independent replication; costs, missingness, uncertainty, treatment confounds; references checked and statements removed; remaining gaps ranked by effect on the central conclusion.

Status: `DRAFT_WITH_GAPS`, `READY_FOR_SCIENTIFIC_REVIEW`, or `NEEDS_EVIDENCE_CORRECTION`. These describe the draft, not submission readiness; no venue acceptance is promised. Preserve original confirmation claims at their original scope; do not convert token matching into equal compute, oracle unions into selected accuracy, or post-treatment completion groups into causal evidence.
