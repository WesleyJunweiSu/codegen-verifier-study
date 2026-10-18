---
name: research-landscape
description: Compare code-generation verification, reasoning, sampling, and research-harness methods against this project's current question. Use for recent related work, reproducibility checks, or choosing a narrow upstream adapter; not for installing whole frameworks or claiming novelty from a repository list.
---

# Research landscape for Codegen Verifier

Version 2 (2026-10-18). Inherits [codegen-research](../codegen-research/SKILL.md) boundaries. Upstream snapshots are evidence of what a source says, not installed runtimes or reproduced results.

## Inputs

The question in [direction v3](../../docs/research-direction-v3.md), relevant [ledger](../../docs/claim-ledger.md) claims, [related work](../../docs/related-work.md), the [autoresearch landscape](../../docs/autoresearch-landscape-20261018.md) and [upstream-lock](../../docs/research-agent/upstream-lock.json). Keep the distinctions explicit: useful reasoning content vs extra computation; candidate selection vs candidate generation; research workflow vs measured model capability.

## Procedure

1. Identify the nearest competing mechanism and the strongest explanation of the same observed effect.
2. Read primary papers and official implementation files; verify time-sensitive claims with web tools, recording access date and version date separately. Never execute installation commands, candidate programs or API demos in this step.
3. Trace the method to actual inputs, model calls, control flow, selection, evaluator, budget accounting and reported cohort; a README alone verifies none of these.
4. Compare with this repository's frozen baselines and exposure history.
5. Propose the smallest discriminating comparison or adapter and say what evidence would show it adds no value.

To pin a new source: add it to [configs/upstream-sources.json](../../configs/upstream-sources.json) and run `python -B scripts/pin_upstream.py --only <id>`; the lock records commit, date, license, bytes and SHA256. Sources without a clear license stay `sha_only_leads`.

## Output: one method-comparison document in `docs/`

Per method: primary paper, official repository, exact files, full commit SHA and file hash (else `UNPINNED`); license actually checked and unresolved subcomponent terms; claimed contribution, setting, model, controls, budgets; local requirements and unavailable components; reproduction depth `SOURCE_INSPECTED` / `ENTRYPOINT_RUN` / `METHOD_REPRODUCED` / `PROJECT_TRANSFER_TESTED` with artifacts for every execution claim; difference from this project and the concrete comparison that could resolve it. End with a ranked next decision, dependencies and unverified claims.

Failure semantics: `NOT_VERIFIED`, `BLOCKED_REQUIRED_BACKEND`, `NATIVE_FAIL` vs `ADAPTER_GAP` (attach evidence before attributing cause), `NOT_SELECTED`. Never call a paper-only method locally reproducible, a demo a reproduced result, or a transfer failure a refutation.
