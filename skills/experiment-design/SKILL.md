---
name: experiment-design
description: Draft a bounded Codegen Verifier experiment card and review its controls, exposure, resources, and recovery semantics. Use before new generation or a separately reviewed interruption recovery; producing a proposal does not launch a run or reopen a frozen protocol.
---

# Bounded experiment design

Version 1. Original project adapter; no upstream orchestration runtime is bundled.
Read [codegen-research](../codegen-research/SKILL.md) first; its state, execution and evidence rules apply.

## Establish the decision

Read the latest [PROGRESS](../../PROGRESS.md), relevant parent artifacts, [claim ledger](../../docs/claim-ledger.md), and [direction v3](../../docs/research-direction-v3.md).
Use [program.md](../../program.md)'s experiment-card fields and existing `runs/<id>/` conventions; do not create a competing experiment registry.
Compare the proposed intervention with a stronger control, more independent tasks, or an external/model replication before adding infrastructure.

## Produce a reviewable card

Write `runs/<new-id>/experiment-card.md` for a new proposal, or update an existing card only if it is not hash-bound. Link the parent run and its exact artifacts.
Cover every field in the program template, with particular attention to:

- Estimand, primary contrast and strongest alternative explanation; the decision changed by positive, null and ambiguous results.
- Fixed task IDs/revision and exposure status; independent task count versus repeated seeds or calls.
- Arms, sampling, shared/cache identities and intended causal distinction. Describe bundled changes honestly.
- Generation, verification, execution, retries and failed-attempt costs; actual versus ceiling-based budget matching.
- Absolute wall deadline, per-call and total ceilings, closing reserve, local memory guard and applicable spending cap.
- Allowed edit paths, frozen source/input/model identities, selection seal and later scoring boundary.
- Full-cohort failure/unknown handling, paired comparisons, uncertainty, multiplicity and prospective stopping rule.

List unresolved dependencies explicitly. Use `PROPOSAL` until implementation, review and frozen prerequisites support execution; a polished card is not a runnable release.

## Codegen verifier comparisons

For a new selector, fix the candidate pool first and compare the existing selector, disagreement investigation, shared-error challenge and their combination as justified by resources.
Selection and code repair are separate arms: repair creates candidates and consumes additional generation budget.
Behavioral disagreement is not a correctness label. Specify admissible public evidence, validity checks, fallback decisions and handling of unsupported generated oracles.
The inner verifier receives only permitted task/candidate/visible-evidence views, never the research agent's unrestricted repository context or hidden answers.
Freeze any development-learned skills and selector before eligible final evaluation; adaptive development gains remain development evidence.

## Interrupted-run exception

Inspect the actual host and latest journals before planning continuation. Frozen no-retry and absolute-budget rules override generic advice to resume missing keys.
When a run is interrupted, first design a separate recovery review or partial-seal path in new artifacts, preserving original journals and hashes.
Distinguish saved calls, attempted-but-lost calls and never-started calls. Retain missing outcomes and unobserved cost as unknown or justified bounds.
Do not restart a generator/helper, retry a lost key, remove a lock, synthesize a normal completion seal, or reset an expired budget under this design skill.
Any permitted recovery must state its exact keys, remaining original ceilings, operational deviation, exclusions and seal/scoring prerequisites. If the original deadline expired, propose analysis/partial sealing rather than fresh generation under the old run.

## Review and exit

Return the card path, a concise protocol critique, unresolved prerequisites, and the next authorized action.
Use `READY_FOR_FREEZE`, `NEEDS_REVISION`, or `BLOCKED_DEPENDENCY` for design readiness; none means scientific success or automatic execution permission.
If a required backend or measurement path is unavailable, preserve the proposal and continue independent analysis. Never substitute simulated numbers for experiment results.
Make evidence-changing decisions reviewable before execution; do not silently turn a missing-result investigation into a new sweep.

## Method inspiration

[ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) supplies design/ablation ideas; [AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3) supplies staged evidence ideas.
The [integration source map](../../docs/autoresearch-integration-20261017.md) explains their scope. This adapter retains the existing project harness and does not install or reproduce those systems.
