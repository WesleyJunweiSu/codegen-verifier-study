---
name: paper-synthesis
description: Draft or revise Codegen Verifier paper sections from audited experiment artifacts and the claim ledger. Use for methods, results, related-work positioning, limitations, and research-gap planning; not to invent missing results or imply conference acceptance.
---

# Evidence-bound paper synthesis

Version 1. Original project adapter; writing quality does not upgrade the strength of experimental evidence.
Read [codegen-research](../codegen-research/SKILL.md) first for current state and shared scientific boundaries.

## Required inputs

Use the [claim ledger](../../docs/claim-ledger.md), latest relevant [PROGRESS](../../PROGRESS.md), audited per-run results and protocols, and the current method comparison from [research-landscape](../research-landscape/SKILL.md).
If evidence review is missing or a numerical discrepancy remains, apply [evidence-review](../evidence-review/SKILL.md) before presenting the affected result as established.
Read relevant older reports as historical sources; do not overwrite them or let a stale status outrank later artifacts.
Use the user's requested draft format and destination; absent a specified format, continue the repository's report conventions.

## Build the argument from supported claims

1. State the scientific question and the precise gap relative to the nearest code-generation methods.
2. Map each proposed contribution to a ledger claim, actual run, control and scope. Mark unsupported contributions as research questions.
3. Describe implemented methods from versioned code and frozen protocols, including selection, fallback, parsing, runtime and evaluator behavior that can change conclusions.
4. Build numerical tables from audited outputs. Preserve all arms, full cohort denominators, unknowns, paired comparisons and failed-attempt costs.
5. Explain results against the strongest alternative explanation; retain negative and inconclusive findings when they constrain the argument.
6. List limitations and the smallest missing experiment that could change the conclusion. A writing pass does not authorize that experiment.

Do not insert plausible numerical placeholders into result tables. Use explicit `NOT MEASURED`, `NOT VERIFIED`, or a plainly labelled planned-analysis note.

## Related work and provenance

Use primary papers and official implementations for factual descriptions and citations. Verify bibliographic fields and publication status before adding a reference.
Compare mechanisms relevant to codegen: execution agreement, independent sampling, test generation, self-repair, trace intervention and agentic verification.
Use recent leads in the [integration source map](../../docs/autoresearch-integration-20261017.md), including VeriHarness and ReVeal when applicable; verify current sources rather than asserting completeness from that dated list.
Distinguish using a tool, reproducing its published method, and transferring one principle to this harness. Cite the actual adopted idea and record material deviations.
Do not frame a collection of agents/skills as algorithmic novelty without a supported method-level distinction.

## Required draft package

Return the draft and a compact traceability appendix or companion table containing:

- Each substantive result sentence/table row and its ledger claim, run ID, saved artifact and source version.
- Exact cohort/exposure status and whether the result is original confirmation, adaptive development, diagnostic, or independent replication.
- Reported costs, missingness, uncertainty and known treatment confounds.
- References actually checked, unresolved citations and unsupported statements removed or narrowed.
- Remaining evidence gaps ranked by their effect on the paper's central conclusion.

Keep scientific findings separate from infrastructure checks. A successful install, contract test or automated review does not establish a model gain.
Do not convert output-token matching into equal compute, an oracle union into selected accuracy, or post-treatment completion groups into causal evidence.
Preserve original confirmation claims at their original scope; writing them again does not create new replication evidence.

## Failure and completion

Use `DRAFT_WITH_GAPS` when core experiments or citations remain unavailable, `READY_FOR_SCIENTIFIC_REVIEW` when every substantive claim is traceable, or `NEEDS_EVIDENCE_CORRECTION` for contradictions.
These statuses concern the draft, not submission readiness or acceptance. Do not promise ICLR, ICML, NeurIPS or AAAI acceptance from tools or prose quality.
An additional model critic may identify omissions, but is not independent peer review. Submission, publication and paid external review require their own applicable authorization.

## Method inspiration

[ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) motivates result-to-claim writing, and [AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3) motivates keeping final evaluation and evidence separate from manuscript generation.
This adapter contains original project instructions and does not bundle upstream runtimes, claim reproduced upstream results, or copy a third-party writing-skill collection.
