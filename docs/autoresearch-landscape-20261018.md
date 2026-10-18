# Autoresearch skills and harnesses: what is pinned, what transfers, what does not run here

Checked 2026-10-18 (UTC) with the [research-landscape](../skills/research-landscape/SKILL.md) procedure. Supersedes the reading list in [autoresearch-integration-20261017.md](autoresearch-integration-20261017.md) for source status; the scientific plan in that document's section 7 still stands. Every source below is pinned by full commit and file SHA256 in [upstream-lock.json](research-agent/upstream-lock.json) via `scripts/pin_upstream.py`; the snapshots under `docs/research-agent/upstream/` are reading material, not installed tools, instructions or reproduced results.

## Verdict

- **No full pipeline on this list runs on the project's hardware** (RTX 5070 Ti Laptop, 12,227 MiB, Windows, Qwen3-4B BF16, no paid API): AI-Scientist-v3 and AutoResearchClaw need hosted coding-agent credentials plus Docker; VeriHarness needs Linux user namespaces, Node ≥ 22.19 and the pi runtime plus a provider endpoint; ARIS cross-model review needs a second model subscription or API; Orchestra's autoresearch skill is an unbounded `/loop`. Reproduction depth is therefore `SOURCE_INSPECTED` for all of them. Nothing here was executed.
- **What transfers** is four mechanisms, all already carried by the project skills and harness after the 2026-10-18 optimization: bounded keep/discard batches with a fixed evaluator (Karpathy → `program.md`), experiment queue / result-to-claim / review loop (ARIS → task queue, claim ledger, critique pass), evidence/resolve/falsify split for an inner verifier (VeriHarness → future `evidence_verifier` policy, P1), and evaluator-computed versus self-reported evidence (AI-Scientist-v3 → evidence-review).
- **No harness or skill supplies what the paper still lacks**: a complete budget-matched iid sampling pool on BigCodeBench (P0), a second model or qualified external benchmark, and selector ablations on a fixed candidate pool. See section 7 of the 2026-10-17 integration note.

## Pinned sources

| id | Repository (commit, date) | License checked | Files pinned | Reproduction depth / local feasibility | What we transfer |
|---|---|---|---|---|---|
| aris | wanshuiyin/Auto-claude-code-research-in-sleep `15c0b799` 2026-10-17 | MIT | LICENSE, README, 10 skills (experiment-bridge, ablation-planner, result-to-claim, auto-review-loop, experiment-queue, meta-optimize, citation-audit, integrity-forensics, research-pipeline, rebuttal) | SOURCE_INSPECTED. Markdown skills usable by any agent; cross-model review needs Codex/second model (`BLOCKED_REQUIRED_BACKEND` here) | queue + claim mapping + skeptical review pass; citation/integrity audit checklist for paper-synthesis; silent reviewer skip → explicit `NOT_VERIFIED` |
| arex | VectorSpaceLab/AREX-Skill `ac3fe1af` 2026-09-03 | Apache-2.0 library; CLI MIT, subcomponents not audited | LICENSE, README, disco-meta-skills.md, 17 DisCo skill texts | SOURCE_INSPECTED. CLI needs Node ≥ 22.19 + model | verdict vocabulary PASS / SKILL_GAP / NATIVE_FAIL / BLOCKED_REQUIRED_BACKEND / SKIP_* for reproduction reports |
| veriharness | google-research/veriharness `0f10db98` 2026-10-02 | Apache-2.0 | LICENSE, README, driver.py, all SKILL.md + ledgers + prompts (29 files) | SOURCE_INSPECTED. Linux userns + Node + pi + provider; README states its post-hoc skills are not a held-out test | dual investigation with file isolation, adjudication on signed ledgers, evidence-first selection → inner verifier design; no transient retries, no mutable outputs |
| ai-scientist-v3 | SakanaAI/AI-Scientist-v3 `2b8aa392` 2026-10-15 | Apache-2.0 | LICENSE, README, 13 docs incl. evaluation_evidence.md | SOURCE_INSPECTED. Hosted agents (`--allow yolo`), Docker, GPU presets | sealed final evaluation; evaluator-computed metrics separated from candidate diagnostics; degraded-phase reporting |
| karpathy-autoresearch | karpathy/autoresearch `228791fb` 2026-03-25 | **no LICENSE file in repo**; ideas quoted only | README, program.md | SOURCE_INSPECTED. Training loop irrelevant to inference study | bounded single-change batches; keep/discard with fixed metric; already in program.md |
| orchestra-ai-research-skills | Orchestra-Research/AI-Research-SKILLs `773a5294` 2026-06-15 | MIT (per-skill libs vary) | LICENSE, README, autoresearch, bigcode-evaluation-harness, lm-evaluation-harness skills | SOURCE_INSPECTED. npm installer; autoresearch skill is a `/loop` + heartbeat design, **not adopted** | tool-usage notes for BigCode harness only; our scorer stays the frozen restricted-Docker path |
| kdense-scientific-agent-skills | K-Dense-AI/scientific-agent-skills `a1043ef5` 2026-10-12 | MIT root (LICENSE.md) | README, statistical-analysis, scientific-critical-thinking, scientific-writing | SOURCE_INSPECTED. Statistical skill wants Python ≥ 3.12; paper has no task-level evaluation | review checklists for alternative explanations and statistical reporting; paired task-level design stays ours |
| meta-harness | stanford-iris-lab/meta-harness `8123ccab` 2026-10-01 | MIT | LICENSE, README, ONBOARDING.md | SOURCE_INSPECTED. Claude Code + cloud backends by default | development-trace vs inaccessible-final-test boundary; candidate baseline for a later harness-search comparison |
| shinka-evolve | SakanaAI/ShinkaEvolve `8adc053a` 2026-10-05 | Apache-2.0 | LICENSE, README, 4 skills | SOURCE_INSPECTED. Model service + evaluator | program-evolution archive idea for a narrow policy search later; not a pipeline |
| autoresearchclaw | aiming-lab/AutoResearchClaw `be4ba475` 2026-08-19 | MIT | LICENSE, README, config example | SOURCE_INSPECTED. Model API; `simulated` mode must be refused | staged pipeline reference only |
| agent-laboratory | SamuelSchmidgall/AgentLaboratory `d9017d90` 2025-08-20 | MIT | LICENSE, README | SOURCE_INSPECTED | HITL stage design; EMNLP 2025 Findings |
| station | dualverse-ai/station `f2603c81` 2026-10-14 | Apache-2.0 | LICENSE, README | SOURCE_INSPECTED. Multi-agent deployment | open environment reference; not our runner |
| academic-research-skills | Imbad0202/academic-research-skills `cfd081d8` 2026-10-18 | **CC-BY-NC-4.0** (non-commercial) | LICENSE, README | SOURCE_INSPECTED. Needs `ANTHROPIC_API_KEY`; never runs experiments; reviewer `NOT_CALIBRATED` by its own README | read-only reference for writing/integrity checks; not copied into distributable project skills because of the NC term |

SHA-only leads (no license or not a harness): lingzhi227/agent-research-skills (`9e6c085d`, no license statement, 31 skills with scripts, no evaluation evidence), brycewang-stanford/Auto-Research-Skills (`f3daef3f`, CC0 aggregator of 87 submodules; its README warns of skill-name collisions), MetaSkill-AI4AI, Self-Harness, ReVeal (RL method; related work).

Literature tools from the user's list (paper-qa, STORM, gpt-researcher, Paper2Code) are retrieval/writing aids, not harnesses; they are `NOT_SELECTED` for this phase because the bottleneck is controls, not literature volume.

## Mapping to this repository (after the 2026-10-18 optimization)

| Upstream mechanism | Where it lives here |
|---|---|
| Bounded batch, fixed evaluator, explicit budgets (Karpathy, ARIS experiment-bridge) | `program.md` card; `src/verifier_study/bounded_session.py`; `scripts/launch_bounded.py` |
| Experiment queue / parent links (ARIS experiment-queue, AIDE) | `docs/research-agent/task-queue.json`; `runs/<id>/experiment-card.md` parent fields |
| Result-to-claim, review loop (ARIS, CycleResearcher) | `docs/claim-ledger.md`; evidence-review skill; critique pass in program.md |
| Reproduction verdicts (AREX) | research-landscape skill failure semantics |
| Evidence vs self-report; sealed final (AI-Scientist-v3, Meta-Harness) | restricted-Docker scorer; `configs/reserve-policy.json`; evidence-review |
| Evidence / resolve / falsify verifier (VeriHarness) | not yet implemented; candidate P1 experiment `evidence_verifier` with fixed candidate pool (see integration note §6.3) |
| Interruption disposition (none upstream handles it) | `scripts/run_state.py`, `scripts/trace_content_recovery.py`, interruption-recovery skill |

## Ranked next decision

1. Finish the October17 disposition and score the saved 51 calls (queue items 1–3).
2. Freeze the P0 budget-matched iid pool on BigCodeBench development48 using `BoundedSession`.
3. Only then design the VeriHarness-style inner verifier as a separate arm on a fixed candidate pool.

Unverified: commit dates come from the fetched commit objects, not from an API; licenses are the root files at the pinned commit; no claim about any source's paper results was reproduced.
