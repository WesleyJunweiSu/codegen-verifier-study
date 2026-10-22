# Experiment checkpoint

Updated 2026-09-12. **Frozen 180-task confirmation complete; routing v2 and reasoning-budget development ablations complete and negative.** Read report v0.8 for the confirmed result. Older pending-state notes below are historical.

## Verified results

- Private repo: https://github.com/WesleyJunweiSu/codegen-verifier-study. Local branch codex/research-protocol, push HEAD:main.
- MBPP+ v0.2.0 split: 60 development / 60 calibration / 180 confirmation / 78 reserve. Calibration and reserve remain unused. Confirmation is now scored: never treat it as fresh tuning data.
- Original 20 development: selected 12/20, reasoning resample 17/20. Additional 40: baseline/nonthinking 32/40, reasoning 33/40. Do not present the pilot gain as confirmation.
- Final confirmation: first 103/180 (57.22%), selected and nonthinking resample 107/180 (59.44%), reasoning resample 118/180 (65.56%). Primary +6.11 pp; paired wins11/losses0; exact two-sided McNemar p=0.0009765625; bootstrap95 [2.78,10.00] pp. Full coverage through baseline fallback, not abstention.
- Public-trigger detection matrix: TP41 FP0 FN32 TN107. Final reasoning transition: wrong->correct11, correct->wrong0, correct->correct107, wrong->wrong62. Post-confirmation diagnostics only.
- Both extension arms 41 calls; reasoning72,297 output tokens vs nonthinking2,316. Reasoning27 capped/26 incomplete; all attempts retained. Common inputs720 candidates+180 test responses. Uncontrolled desktop stall in common test generation; no steady GPU/serving latency claim.
- Routing-v2 development: 6 old calls reused +6 new calls (4,673 new tokens). Every reasoning arm33/40, every nonthinking arm32/40; expanded trigger and full-public-pass tie replacement produce no extra gain. All seven methods and the one correct flagged baseline retained.

## Artifacts and provenance

- Final confirmation protocol configs/confirmation-protocol.json frozen at7ef1103, SHA4e9c553d85c58b9676f553ae1a999407f1a1dd73efafc9a837a989c46fb84b31. Bound source files remain unchanged.
- Base run runs/mbpp-confirmation-20260911; complete and committed0a87cf1. Visible-only workflow34670369963.
- Extension runs/mbpp-confirmation-extensions-20260911; complete inputs c21dc73; visible workflow34673629219. Frozen decisions committed f44fdd6 before final score34673699627. Analysis committed32fa17b. Includes summary.json, task-results.json and postconfirmation-diagnostics.json.
- Routing runs/mbpp-routing-v2-development-20260911; workflow34670358137 at57a8478. Imported visible/ and linux/, summary.json and both workflow records. Pre-generation schema-only fix preserves old plan and hash audit.
- reports/technical-report-v0.8.md is current. README, claim ledger and Chinese interview notes include the confirmed result with cost limitations.

## Active jobs and resumption

No project GPU generation or Actions job remains active. Confirmation coordinator journal runs/confirmation-continuation-20260912/state.json is complete. Session57017 finished; routing session49432 finished. Do not restart completed generators or redispatch completed scoring jobs. The routing queue file's scoring_dispatched_import_artifacts_next state is historical; its artifacts have now been imported and analyzed.

Revalidate saved results using scripts/analyze_confirmation.py, scripts/build_confirmation_diagnostics.py and scripts/analyze_routing_v2.py. The frozen analyzers check protocol/input/code/decision hashes. Thirty-six unit tests pass. Never execute generated code on the Windows host; only use restricted Linux Docker workflows. No paid GPU/API without an explicit spending cap.

## Next research decision

The current policy has a confirmed split-level gain. Expanded development routing adds cost without benefit and should not be adopted. Investigate incomplete reasoning on DEVELOPMENT tasks next: test budget/completion controls with matched comparators, all triggered tasks and retained failures. Freeze any new policy before using independent new evidence. Reserve78 must not be casually opened or repeatedly reused. The completed180 results cannot serve as another untouched confirmation of an adjusted policy.

Before claiming conference readiness, finish nearest-work reproduction and broader external/model/seed validation. No novelty, SOTA, production deployment or equal-compute superiority claim. Interview-ready evidence and quantitative bullets are in docs/interview-notes.zh.md.


## 2026-09-12 13:03 UTC — next development cap ablation prepared

See docs/development-budget-ablation.md. New fixed run mbpp-budget-development-20260912 compares cached2048 (index7) versus new4096 (index8) reasoning on all three original public-failure triggers, retaining all40 tasks. Only3 new model calls, no new tests. Generator scripts/generate_budget_development.py; config configs/development-budget.json; repair-plan and cached records already saved. Both visible-evidence and score-frozen workflow choices support this run.

First attempt deferred before model load:8849MiB free versus9216MiB guard. No active job was started, zero new calls. Resume when GPU headroom permits; do not use calendar delay as a gate. Current confirmed result remains118/180. All36 tests pass and old confirmation hashes unchanged. Follow the visible -> freeze -> hidden-score order in the budget-ablation document; do not use the four-arm-only analyze_transfer.py for the two new cap arms without adapting a separate analyzer.


## Budget batch resumed after user request

GPU free9270MiB at restart; model successfully loaded. Active generation exec session55060, parentPID25940/childPID39960. Do not launch another generator. New scripts/continue_budget.py waits for this process then validates46 records, commits inputs, dispatches/imports visible-evidence, freezes decisions, dispatches/imports score-frozen, and runs scripts/analyze_budget_development.py. Its journal lives at runs/mbpp-budget-development-20260912/continuation-state.json. Inspect journal/process before manual dispatch or staging to avoid concurrent Git operations. The analyzer checks original2048 labels, all three methods, code/decision hashes, rescue/regression matrices and cached/new cost. All36 tests pass. No new accuracy claim until final artifacts are complete.

## Current completion and cross-device entry

The budget continuation journal is now `complete`; the original visible workflow 34696110293 and final score workflow 34732911557 both succeeded. Frozen decisions and Linux evaluation were imported, analyzed and committed at c7e08cc. All 40 tasks remain: baseline32/40, reasoning_2048 33/40, reasoning_4096 33/40. Both reasoning arms have one incomplete attempt among three triggers; output tokens rise4580→6628, with zero additional rescue and zero regression for the larger cap. Do not resume this completed batch. This underpowered three-trigger result is inconclusive about larger budgets; no improvement was observed here, but the route is not ruled out. Confirmation remains118/180 versus107/180.

`AGENTS.md` in the repository root gives future Codex sessions a concise research contract; `docs/remote-access.zh.md` explains Mac/iPhone Remote setup. The currently saved Codex project is the parent Project Builder folder, so add this repository as a separate local project with this folder primary to automatically load AGENTS.md in new remote tasks. The current task is renamed and pinned. Remote host pairing requires the user's QR scan and account verification on their own devices; the project files alone cannot enable remote access.


## Concise-prompt development ablation started

Run mbpp-concise-development-20260913 freezes a task-independent concise-reasoning suffix before generation. Three cached original-prompt controls versus exactly three new calls, same seeds/sampling/BF16/2048 cap, all40 tasks and strict public replacement retained. No confirmation/reserve tuning. Config development-concise.json; generator generate_concise_development.py; continuation continue_concise.py; analyzer analyze_concise_development.py. All36 existing contract tests pass. Check the process and journal before resuming; no gain claimed before immutable Linux scoring.


## Concise-prompt batch complete

All three new calls and both isolated workflows completed; journal stage complete, result commit8f989a1. Original reasoning33/40 versus concise32/40, zero wins and one loss (Mbpp/801). Costs4580 cached versus3991 new output tokens; both have1/3 incomplete. Underpowered, inconclusive three-trigger comparison; no general rejection of concise prompting; confirmed180 result unchanged. See docs/development-concise-ablation.md. No GPU generator or continuation remains active. The first continuation launch lacked psutil in the CPU environment; resuming with the existing techblog environment completed successfully without duplicate generation/dispatch. Use that environment for process-waiting continuation scripts.


2026-09-13 interpretation correction: this small development ablation is underpowered and inconclusive about general superiority or futility. Observed counts remain valid. The budget and concise comparisons have only three paired triggered tasks; the routing study has six triggers, of which only three are newly added. The full40 denominator describes pipeline accuracy, not40 independently treated tasks. Historical no-gain language must not be read as falsification. Former calibration is now reassigned to development under split-manifest-v2.json; no new generations have been made on it.


## 2026-09-13 review corrections complete; no new generation

Report v0.9 supersedes development-ablation interpretations. Completion audit reproduces15 completed/11rescues/19049tokens versus26 incomplete/0rescues/53248tokens. Parser returns empty code for unfinished reasoning; post-selected completion association is not causal faithfulness. Actual cost72297tokens remains31.22x and6572tokens per rescue; completed-subgroup1732tokens per rescue cannot replace it. Small routing/cap/concise observations are underpowered and inconclusive, not general refutations.

User authorized reassignment of calibration60. New immutable-cohort manifest configs/split-manifest-v2.json keeps the original manifest unchanged:development120, primary100=(additional40+former calibration60), legacy20, calibration0, confirmation180, reserve78. No new model calls or reserve access. Next: baseline generation for reassigned60, visible triggers, then freeze an executable paired cap2048/4096/8192 and matched-output-budget nonthinking protocol. docs/research-direction-v2.md is design only, not a runnable frozen protocol. Related work now includes Olausson2024; full reproduction pending.


## 2026-09-13 current direction v3 and protected evaluation budget

User requested transfer of the last two reviews' reasoning into future research decisions. README headline now asks when extra serial reasoning contributes information beyond compute;118/180 is retained as motivating evidence. Current roadmap docs/research-direction-v3.md supersedes v2 scheduling. P0: new60 baseline/cohort audit and matched-budget sampling, then external benchmark and model axes. P1: paired early-answer/error/paraphrase/filler interventions with full/no-trace anchors and shared cap cohort. P2: entropy diagnostic section, no independent reserve experiment. No new generations or model downloads in this revision.

Reserve78 is reserved for ONE final frozen claim, only after external-benchmark replication and prospective precision/power assessment; no cap tuning or exploratory use. Policy configs/reserve-policy.json plus digest and AGENTS instructions preserve this rule; this is a declarative restriction, not a newly implemented runtime guard. External evaluation is also finite and must be protected against adaptive reuse.

Corrections integrated: KM cannot extrapolate beyond2048 using only2048-censored observations; historical total output length is not delimiter event time. Filler prefill does not match autoregressive compute. Normalized content contrast is unstable near zero denominator and not a causal percentage. Mechanism studies on development remain exploratory without independent replication. Cohort gaps warrant an audit, not label-driven reshuffling. Qwen2.5 is not a non-Qwen family; local GPU is12GB, not24GB; no paid spend authorized. Scope excludes serving frameworks,27B,multimodal,repo repair and new repos.90days is a milestone horizon, not mandatory waiting.

Next execution starts with new60 baseline and the budget-matched control design; check active jobs before generation. Exact external checkpoints/windows and executable intervention protocol remain to be frozen. No claim that proposed tracks have run or that faithfulness has been demonstrated.


## 2026-09-13 heartbeat: reassigned60 baseline prepared

No local Python or active Actions jobs found. Frozen configs/development-reassigned60.json and scripts/generate_reassigned60.py reuse the original baseline settings/seeds on exactly60 reassigned development tasks:240 candidates plus60 public-spec test responses. No hidden scoring or reserve access in generation. Check runs/mbpp-development60-20260913 progress and live process before resume; next step after complete generation is visible-only evaluation.


## 2026-09-14 reassigned60 generation complete

Validated all240 unique candidate keys and60 test responses, frozen generator hash, and enrollment. Total21098 output tokens,909.635 recorded generation wall-seconds. No Python jobs active. Next stage is visible-only Linux evaluation; accuracy and public-failure trigger count are not yet known. Reserve untouched.


## Reassigned60 visible-stage recovery

Workflow34846853016 failed after matrix generation because consensus CLI run-name choices omitted the new60 batch. No hidden labels loaded. New consensus_development_linux.py differs only by adding the new run name; dedicated development Dockerfile leaves original confirmation sources unchanged. Retry will preserve the failed run in journal and reuse all generation bytes. User reiterated protecting independent evaluation: next optimization remains on development only, with no reserve/external holdout scoring.


## New60 visible evidence complete; next development contrast

Retry succeeded after the CLI allowlist-only fix; artifacts committed1d37756. New60 selected baselines have11 public-failure triggers. Together with the existing additional40 cohort's3, the primary100 cohort has14 triggered tasks (not100 treated pairs). Hidden new60 correctness has not been read. This supplies a larger development cohort for the priority matched-output-budget reasoning versus independent nonthinking sampling comparison; no independent holdout or reserve is used. Trigger census saved in visible-trigger-summary.json. No new intervention generation launched in this turn; exact budget-control runner and executable protocol remain next work.


## 2026-09-15 matched-output-budget development batch prepared

No running local/Actions job found;11151MiB free. Config matched-budget-development.json and generate_matched_budget.py freeze14 public-failure tasks within primary100, two2048-output-token-ceiling arms: one reasoning call versus sequential independent nonthinking sampling. Actual tokens including truncated final sample charged; no correctness-driven stopping. New seed schedule/all new extra calls. Baselines/tests reused. Public-only best-score/earliest-index selection and strict replacement fixed before hidden evaluation. No reserve/external holdout access. Generation can resume by exact keys; isolated variable-pool selection/scoring adapter remains next work.


## 2026-09-16 matched-budget generation completed

Validated993 records:100 reused baselines plus893 new calls. Reasoning14 calls/18241 output/1446 input tokens,8 completed; nonthinking879 calls/28672 output/95892 input tokens. Same2048 output-budget ceilings do not imply equal realized cost; repeated prefill is substantial. Public-only selector adapter implements frozen strict improvement and earliest-index ties;39 tests pass and old confirmation hashes valid. Continue with scripts/continue_matched_budget.py; journal in this run. No hidden outcome inspected yet; preserve reserve.

## 2026-09-16 matched-budget batch complete

Public-only selection and frozen hidden development scoring succeeded; continuation stage complete. Baseline72/100, reasoning77/100, budget-limited nonthinking72/100:5 rescues,0 regressions,14 treated pairs. New60 contributes40 baseline/44 reasoning/40 nonthinking; old40 remains32/33/32. Reasoning14calls18241output1446inputtokens versus nonthinking879calls28672output95892inputtokens. Same ceilings, unequal realized compute.8/14 reasoning completed. Post-hoc candidate-oracle audit finds0 correct nonthinking pools/14, indicating limited useful diversity for this preset, not a demonstrated selector failure.

Full results cbd4dea; docs/matched-budget-development-results.md qualifies adaptive small-sample evidence and costs. No reserve or external evaluation used. Next priority is frozen external replication and cohort audit, not claiming causal faithfulness or spending reserve. All39 tests passed; no active generator/continuation remains.


## 2026-09-17 external replication preflight

No local/Actions jobs active; matched-budget batch remains complete. Pinned official LiveCodeBench source and dataset metadata without loading tasks or labels. All10 local checkpoint fingerprints match verified remote revision. Temporal enrollment is not frozen: distinguish repository creation, snapshot update and exact-weight publication; current dataset metadata predates the conservative snapshot bound. Upstream constructor eagerly decodes private cases, so public-only projection and separate restricted scorer are required. See docs/external-preflight.md and runs/external-preflight-20260917. No new model calls, no new experiment conclusion, reserve untouched.


## 2026-09-18 historical checkpoint verified; external metadata access needs approval

All10 files match the2025-05-19 historical checkpoint; can use a conservative May20 temporal start once eligible metadata is available. Automatic approval rejected a proposed pinned-LCB metadata census because source JSONL includes private_test_cases. Command was blocked before execution; no new task data, hidden tests, generation or evaluation. Removed downloader; do not retry indirectly. Evidence/status in external-preflight-20260917/metadata-access-block.json. Next external enrollment requires explicit permission for separated metadata projection or an official metadata-only source. Reserve remains untouched; previous development result unchanged.


## 2026-09-20 independent cohort audit; external permission still pending

No local/Actions jobs active. Did not retry rejected external metadata access; user approval is still unanswered. Completed descriptive cohort audit using already-scored outcomes only:additional40 baseline80% (Wilson95%65.24–89.50),reassigned60 66.67% (54.06–77.27),historicalconfirmation59.44% (52.15–66.35). All280 selected baseline seeds match the original rule and recorded runtime versions match; prompt-length medians are similar. These checks do not prove exchangeability or explain difficulty. No reshuffling, threshold fitting, new generation or reserve access. Reproducible results in runs/cohort-audit-20260920 and docs/cohort-audit.md. External enrollment remains pending authorization or a genuinely separate official metadata-only artifact.


## 2026-09-23 P2 entropy diagnostic completed on saved development data

External metadata authorization remains unanswered; no retry or new external access. No live jobs found. Completed the independent P2 section on100 already-used development baselines:five task folds, fixed20% train-fold entropy-tail cutoff, no correctness labels used to fit thresholds. No missing entropy. Public-only detects14/28 errors with14 triggers; entropy extension detects18/28 with30 triggers (12 false positives), recall50%→64.29%,precision100%→60%. Matched-count random routing detects16.9216 errors on average; central95% assignment range14–20 includes18. No reliable superiority claim or answer-accuracy gain. No new generation, reserve or confirmation labels. Saved config, fold decisions, source hashes and report docs/entropy-routing-development.md.

## 2026-09-24 user authorization and research-agent operating guide

User approved the previously pending LiveCodeBench metadata read and requested adaptation of Karpathy autoresearch and research-agent literature into Markdown. The explicit four-field projection authorization is saved in `runs/external-metadata-20260924/authorization.json`; prior rejection is retained. No local Python experiments or active jobs in the latest GitHub Actions listing were found before starting the metadata-only census. Its final status is recorded below and in that run's manifest; this is not model evaluation.

Added root `program.md`, linked from AGENTS/README, with a bounded hypothesis/control/budget experiment loop, parent experiment cards, fixed evaluator and protected data boundaries, evidence critique, uncertainty-aware decisions and exact resumption. `docs/autoresearch-methods.md` separates Karpathy's engineering reference, verified ICLR2025 ADAS/CycleResearcher and NeurIPS2025 AI-Researcher, and AIDE/AI Scientist-v2 preprints. This is a project-specific workflow adaptation, not an installed global skill, new agent framework, or reproduced automated-science result. No scheduling change or new model run. Fixed a stale README sentence that incorrectly said the development budget control had not run.41 contract tests pass, including metadata allowlist/date-boundary checks.

### Metadata census completed; current snapshot has no eligible external tasks

Pinned LCB revision0fe84c3912ea0c4d4a78037083943e8f0c4dd505 contains1055 unique tasks, date range2023-05-07 to2025-04-06. **0 meet the prospective2025-05-20 start.** Six source SHA256s match official LFS records; saved rows have exactly the four authorized metadata fields. June repository modification date was not contest coverage. No private-test payload decoding/inspection, model generation, hidden scoring or reserve access. Metadata transport parsed raw JSON framing in memory under the user's explicit approval; raw rows were not saved.

Two local resource-limit attempts are preserved: first failed with a16MiB line ceiling; second exceeded a2GiB total ceiling after two complete files. The final run used official exact total size4,485,994,821 bytes, a128MiB line bound and15-minute deadline, and saves per-file metadata checkpoints for resumption. See run manifest for actual wall time; historical attempt1's byte counter excludes its rejected oversized line and is a lower bound, not exact network billing. No paid API/GPU calls. These are acquisition failures, not scientific negative results.

**Next:** locate a newer official snapshot by metadata, then freeze eligible development/final IDs and validate synthetic public-only adapters before model calls. Do not repeat this completed census, widen its date criterion or consume reserve. The old permission blocker is resolved; this snapshot's temporal coverage is the remaining obstacle. `program.md` reflects this result. Original confirmation source hashes still verify;41 tests pass. No experiment is left running after census completion.

## 2026-09-25 external-source discovery complete; provider access needed

No local Python experiment or active run in the latest five Actions found; GPU free10127MiB. Original LCB Lite revision is unchanged, so no repeated census/download. Found author-linked LiveCodeBench Pro problem revisionadebffce047dddb7768a86bace6aea4f7425e3bc, with a public-card July–September2025 quarter of144 rows. This is a different benchmark, not LCB v7. Individual date field is absent and quarter/biannual splits overlap; exact dates, duplicate/taskcase coverage and final usable n remain unverified. Saved public schema/file inventory, source hashes and pinned toolkitd614eef4f95b3654bf0758c64e1194b2575850b8 in runs/external-source-discovery-20260925/manifest.json.

Problem dataset is gated:auto, anonymous HEAD401, and standard local Hugging Face token lookup found no token. User needs provider access acceptance and local hf auth login; no credentials should be sent in chat. This is a provider access condition, not a new automatic-approval rejection. Testcase inventory lists706 ZIPs but none was downloaded. No task bodies, hidden tests or model calls.

Pinned toolkit defaults to C++; Python appears in judge support, but the launcher requests privileged Docker and unpinned testcase downloads. It cannot be run under our current restricted evaluation policy without adaptation. docs/external-source-discovery.md records the concrete access steps, language/control implications and fixture gates. Next: after access, metadata/public projection and date/coverage audit, then freeze enrollment and restricted adapter. If waiting on access, development-only work remains available under a separately frozen protocol; do not change the date threshold or consume reserve. This batch is preflight, not a new accuracy result.

## 2026-10-01 development temperature control frozen for execution

The September26 proposed temperature experiment had not been implemented or started before interruption; disk and process checks confirm no incomplete batch or active local/Actions experiment. Local GPU free10435MiB at preflight. External provider access was still pending at the last check; this experiment does not depend on it.

Frozen configs/diversity-budget-development.json and scripts/diversity_budget.py use exactly the prior primary100/14 visible-trigger development cohort. Only new iid temperature changes0.7→1.0, keeping top_p0.8, inherited top_k20, output budget2048/task, call cap768, prompts and per-call seed rule. Reuse100 baselines and14 reasoning outputs; no new reasoning calls. Maximum28672 new output tokens,5400-second generation deadline,9216MiB guard, zero paid API/GPU. Public-only selection freezes before restricted Linux scoring. Primary analysis compares new versus saved old iid; reasoning comparison and unique-code/oracle diagnostics are secondary. No new confirmation/reserve/external outcomes.

43 tests pass and original confirmation hashes verify. Existing visible/scoring workflows only gained an allowlisted new run ID; their isolation remains unchanged. Frozen run manifest and experiment card are in runs/mbpp-diversity-budget-development-20261001. Use scripts/diversity_budget.py execute; inspect actual process, progress.json and continuation-state.json before resuming. Do not claim improved accuracy before the complete batch is scored. Runtime stdout/stderr live under ../tmp/diversity-budget-20261001.*.log; an execution.lock alone does not prove a live worker.

Launch verified after protocold326fbf was pushed: actual execution interpreter PID29544, generator PID18788 (Windows venv wrapper PIDs18412/15232), started2026-10-01T04:15:42Z. First saved generations confirm inference is running, not merely a prepared plan. New outputs are checkpointed after every call. An additional process-handle watchdog scripts/guard_diversity.ps1 enforces the same90-minute generation deadline on the actual interpreter, since stopping a Windows launcher alone may leave its child alive. Guard PID20628; state/digest/deadline in deadline-guard.json. These PIDs are historical observations: always verify current process identity before acting. On generator completion the bounded driver continues visible selection, decision freeze, isolated scoring, analysis and commits automatically. No outcome claim yet.


## 2026-10-01 temperature budget control completed

Nonthinking T1.0 selected72/100 versus saved T0.7 72/100;0 wins,0 losses on14 triggered development tasks. Same2048 output budget per trigger; report input/latency separately. Evidence in runs/mbpp-diversity-budget-development-20261001/temperature-summary.json and generation-audit.json. This is adaptive development evidence, not independent confirmation. Reserve untouched.

### 2026-10-01 completed-batch audit and interpretation

Visible workflow36816233139 and scoring36816280405 succeeded; generated/scored artifacts and automatic progress entry were pushed as6fbc310. No active local Python or recent Actions job remains. Original hashes, frozen decisions,993 scored code hashes, dataset digest and per-trigger budgets verified by the saved-only audit in runs/mbpp-diversity-budget-development-20261001/audit_results.py. No generation or evaluation repeated.

Temperature1.0 generated879 new calls,28672 output/95879 input tokens,1450.43 recorded model seconds, peak allocated8.54GiB. Task/code variants48→53;3/14 tasks gained variants, parseable outputs868→870, and833/876 shared call keys produced identical code. Still0/14 pools contain a correct new candidate and72/100 selected accuracy. Reasoning77/100 is reused. Documented in docs/temperature-budget-results.md and claim ledger. Saved bootstrap[0,0] is a degenerate resampling artifact, not an equivalence bound;14 treated tasks cannot establish general futility. Desktop wall-time differences are not controlled speedups.

Next decision: stop blind temperature sweeps; prepare the bounded paired trace-content protocol (full/no-trace anchors and truncation/filler controls) on exposed development, with source completion strata and all costs. Executable protocol and method review remain prerequisites; no such experiment is currently running. External replication still needs provider login (standard token check remains false) and evaluator adaptation. Do not repeat the access request or census; keep reserve untouched.

## 2026-10-04 paired trace-replay pilot prepared

No local Python experiment or active run in the latest five Actions found; GPU free10766MiB before launch. Frozen56 exact inputs on the same14 public-triggered development tasks (8 completed/6 incomplete source traces). Four paired conditions: observed trace, no trace, half prefix, equal-token dot filler. Each has512 answer tokens,T0.6,p0.95,k20 and a shared per-task answer seed; fixed decisions before isolated scoring. Source final answers excluded. This is context replay, not matched serial compute or a faithfulness proof. Error/paraphrase interventions remain future work. See docs/trace-replay-pilot.md and the run experiment card.

46 contract tests pass and original confirmation hashes verify. CPU preflight caught and repaired the local template's generated think opening and a parent metadata schema assumption before any model calls; record retained. Maximum56 calls/28672 output tokens/3600 generation seconds,9216MiB free-VRAM guard, zero paid spend. In-process deadline avoids Windows launcher-only termination. Save exact input/output IDs and interrupted-call costs. Reserve78 and completed confirmation remain untouched. Next commands: scripts/trace_replay.py generate, then freeze, commit/push, score-frozen.yml for this run, import artifact and analyze. Check actual processes and progress before resuming; do not duplicate calls.

### 2026-10-04 trace-replay batch completed and audited

Protocol7bcadf8 pushed before generation; actual interpreter63400 completed56 calls within211.47 seconds, far below3600-second ceiling. New cost50,935 input/3,617 output tokens,193.11 recorded model seconds, peak9.26GiB, no paid calls. Source traces remain reused cost18,241 output tokens/1,035.10 model seconds. Answer and deterministic decision freeze416dbd6 preceded isolated score workflow37238537511, which succeeded;56 code/decision hashes and score provenance verify. Artifacts in runs/mbpp-trace-replay-development-20261004; final analysis and independent saved-artifact audit completed.

Observed-trace5/14,half-trace4/14,no-trace1/14,filler1/14. Primary observed versus filler4 wins/0 losses; n14 exploratory, not confirmed faithfulness or compute separation. Positive bootstrap lower endpoint is not strong confirmation; only4 discordant pairs and the separately labeled post-hoc exact sign diagnostic is0.125. Source replay matches the original correctness pattern on all14 tasks, so no system accuracy gain. Forced closure produces parseable answers for6/6 originally incomplete sources but rescues0/6. Mbpp/777 succeeds only without trace; post-hoc union6/14 is oracle availability, not a selector result. Full paired matrix, all costs and critique are in docs/trace-replay-results.md; README and claim ledger updated.

Next: freeze validated paraphrase and single-fact error controls, with prespecified seed replication if needed, on already-exposed development. Separate content dependence from filler naturalness; seed repeats do not increase independent n. Do not tune a threshold from the single half-trace loss or claim78/100 from oracle union. External standard HF login check remains false; no repeated access request or census. Reserve78 and confirmation untouched. This batch is complete; no follow-on generation has been launched. Reproduce only with scripts/trace_replay.py analyze and the run's audit_results.py.46 tests pass and original confirmation hashes remain valid.

## 2026-10-05 local semantic-edit pilot frozen

No local Python or active recent Actions experiment found; GPU free9921MiB at preflight. The next bounded batch retains all14 exposed tasks with original/local-paraphrase/single-fact-error conditions and two task answer seeds.70 new calls plus14 exact cached original anchors; independent n remains14.49 contract tests pass. Separate model-assisted semantic review rejected one overly broad439 paraphrase, corrected it to explicit concatenation and then approved all14 narrow facts; initial review is retained. Reviewers inherited historical results and are not blinded or independent human validators.

Source/tokenizer/runtime hashes, actual source spans/public quotes, cache input IDs/seeds/sampling and14 task membership verify. Paraphrase total-trace length changes range-3 to+1 tokens; error changes0 except103 +3. Preserve those differences, not equal-compute claims. Fixed512 answer cap,T0.6,p0.95,k20; maximum70 calls/35,840 output tokens/3600 generation seconds,9216MiB free-memory guard, no paid GPU/API. New scorer workflow has identical execution/isolation to score-frozen.yml and a separate allowlist, preserving the parent's hash-bound file.

Method review of Lanham§2.4/2.6 confirms they regenerate later reasoning after the edited prefix. This pilot retains later reasoning and embedded code, so it is a local robustness/negative-control test, not that faithfulness experiment's replication. Null outcomes may reflect later correction. The primary contrast averages paraphrase-minus-error over two seeds within each task, then across14 tasks; cluster bootstrap by task. No new confirmation/reserve/external exposure. Experiment card and exact input plan are in runs/mbpp-trace-edits-development-20261005. Next: scripts/trace_edits.py generate; freeze all70 new answers before restricted score-trace-edits.yml; verify/join14 cached anchor labels only in final analysis. Check live jobs and progress before any resume.

### 2026-10-05 completed local-edit control and external route

Protocol81f78cf preceded70 new calls; generation completed in225.57s (207.40 model seconds),97,327 input/3,155 output tokens, peak9.26GiB, no cap hits or parser failures.14 original replay anchors reused with exact input/seed/runtime/sampling/code validation and separate cost. Source trajectory costs also retained. Freeze b9c846e preceded restricted score workflow37315656797, which succeeded. Actual interpreter52612 exited; it is a historical PID, not permission to target any current process. All results/costs stored under runs/mbpp-trace-edits-development-20261005.

All three arms score5/14 at each seed (10/28 answers per arm), with zero correctness discordances; independent n14. Degenerate[0,0] cluster bootstrap is not equivalence. Paraphrase changes2/28 code strings (one complete-source and one incomplete-source pair); error changes3/28, all incomplete-source pairs. No accuracy improvement or proof of error propagation/faithfulness. Later retained code/reasoning can override local edits.35 separate saved-artifact review checks passed with no blocking issue; review is same-model-family and nonblind.49 contract tests passed. docs/trace-edits-results.md provides matrix and decision: stop local-edit/seed sweeps and prioritize external evidence.

Parallel official metadata review found an anonymous BigCodeBench-Hard v0.1.4 route: fixed dataset revision298d2cc7b96612e15e47313c3603ee124cee0c1f,148 metadata rows;740 viewer rows are five versions. Official toolkit fixed09dd993f46c3fbf3a799465bb96d524edcb0b199. No task rows/parquet bodies, labels, reference code or tests downloaded; no external generation/evaluation. It is a2024 Full subset, not a post-checkpoint/contamination-free test. Source manifest, schema allowlist proposal, dependency/isolation concerns and license unknowns are in runs/external-bigcode-preflight-20261005 and docs/external-bigcode-preflight.md.

A transport audit found Git normalized the two hash-bound scoring workflows' line endings even though local bytes were unchanged. Scoped -text attributes and re-staging preserve their existing exact bytes; all source hashes for both trace plans now match staged Git blobs. No evaluator logic, scientific configuration, task or result changed; historical commits retained. See git-transport-audit.json. This repairs cross-platform source validation rather than a scientific measurement.

Next executable preparation: a pinned Python3.10 external evaluator with synthetic import/unittest/cache fixtures under unchanged Docker restrictions, followed by authorized public-only projection and a prospectively frozen external development/final split. Do not use historical score fields for enrollment or pool data versions/Full+Hard. LiveCodeBench Pro access remains a separate path, not a reason to wait on all research. Any future P1 continuation experiment needs a new explicit reasoning/answer budget and regenerated suffix; this local null result does not answer it. Reserve78 and confirmation remain untouched. Current batch complete; no follow-on generation launched. Reproduce with scripts/trace_edits.py analyze; review result-review.json before resuming.


## 2026-10-06 synthetic external evaluator preflight frozen

No local Python experiment or active recent GitHub Action found; GPU free10326MiB, but this batch needs no GPU. Before exposing any external task, froze14 synthetic fixtures plus one timeout-environment probe against unchanged generic BigCodeBench evaluator09dd993f46c3fbf3a799465bb96d524edcb0b199. Nine upstream files and licenses retained with exact hashes; no benchmark rows/tests/references acquired. Python3.10.22 image pinned by amd64 digest, NumPy1.21.2/Matplotlib3.7.0 plus fixed core dependencies; not the full benchmark environment.

Static review found empty/all-skipped raw passes, absent environment-error status and a timeout environment-string bug. The fixture driver retains upstream raw results and observes counts separately. Synthetic-only timeout constant1.0 and TestResult observer are explicit deviations, not the final scoring protocol. Restricted Docker/network none/read-only/nonroot/cgroup limits unchanged;600s build,180s container,15min job.53 pure host contract tests pass; no synthetic programs executed on host. Frozen card/protocol and continuation state in runs/bigcode-synthetic-preflight-20261006. No model accuracy claim or reserve/confirmation access. Next: dispatch exactly once, retain all outcomes, then decide core-adapter readiness from saved artifacts.


Synthetic attempt1 (workflow37469732537, freeze80d2d59) failed during pip check before any fixture: base wheel0.46.3 requires packaging>=24.0, conflicting with our23.0 pin. Raw build logs and original protocol retained in attempt-1. Engineering amendment1 changes only packaging to24.2, preserving cases/expected outcomes/evaluator/isolation; no model result. First dispatch404 was a new-workflow registration delay; active registration and no run were checked before the successful dispatch.

Synthetic attempt2 (workflow37470085283, freeze2c027ef) built successfully and completed all14 fixtures with13 matching contracts. Empty/all-skipped raw passes and timeout-env TypeError reproduced. Top-level loop returned expected raw timeout at3.148s, worker exit0, but communicate waited on inherited pipe until15s; marked contract failure, not wrong model answer. All raw records retained. Amendment2 changes only outer log capture/worker cleanup to bounded tmpfs files plus exact-PGID before/after observation; no upstream, case, expected result or timeout/resource change. This uses the final allowed engineering repair in this batch.


### 2026-10-06 synthetic preflight completed and reviewed

Final frozen sourceffda6c9, workflow37470603852 succeeded:14/14 fixed synthetic contracts and separate timeout-env TypeError probe;53 host contract tests. Recorded raw empty/all-skipped passes, in-test timeout as raw fail, and top-level timeout as raw timeout. Final top-level fixture observed one live PPID1 Python orphan in its worker group; cleanup removed it, with no live group members afterward for all14 cases. Specific Manager identity is not established. Separate saved-only model-assisted review verified16 source hashes,14 row identities/counts/statuses, image/driver/fixture provenance, dependencies and Docker restrictions; no blocking issue, not independent human validation.

Success takes17.63 fixture seconds, both executed passes46.73s; three workflow spans total108s with48s build steps. Zero model calls/tokens/GPU/paid API; hosted-runner billing not queried. Attempts1 and2 plus original protocols remain under runs/bigcode-synthetic-preflight-20261006; summary and exact costs include failures. No benchmark task rows/references/tests/labels accessed, no confirmation/reserve use, no model accuracy improvement or external replication. Core Python3.10.22/NumPy/Matplotlib readiness only; not the full148-task environment. See docs/bigcode-synthetic-preflight.md.

Current queue: completed; do not dispatch this synthetic batch again. Next actionable step is authorized public-field-only projection of pinned BigCodeBench-Hard v0.1.4, with protected fields opaque, followed by task library/assets and public-trigger portability review and frozen metadata-based development/final enrollment with precision assessment. A real-task scoring protocol must separately handle invalid/empty/skipped suites, environment readiness, wrong imports and realistic deadlines; the synthetic observer/short timeout is not that scorer. Preserve all original splits and do not pool versions/Full+Hard. LiveCodeBench Pro access remains a separate gated path; no repeated census or request.


## 2026-10-07 external public enrollment frozen

No active local Python or recent Actions experiment; GPU11944MiB free. Frozen Complete variant and hash-ranked48 development/100 final split rule for the pinned148-task BigCodeBench-Hard v0.1.4, before task access. Public metadata only for all148; prompt/scaffold/entrypoint review only on development. Protected solution/test/score/auxiliary columns must never be materialized; raw551905-byte Parquet stays opaque in Git/Docker-ignored data/private. No outcome or library-based exclusion/rebalancing; final100 is not automatically well powered for a6pp effect.59 synthetic/pure contracts pass with installed Python3.12.14/PyArrow24.0.0, no candidate execution. Config/card/reader hashes in runs/bigcode-public-enrollment-20261007. No new model calls or final/MBPP reserve scoring authorized by this preparation batch.


### 2026-10-07 public enrollment and static portability audit completed

Freeze004303b preceded one551905-byte anonymous source download; exact size/SHA verified. Existing Python3.12.14/PyArrow24.0.0 completed projection in0.953s. Actual148 unique IDs yield fixed48 development/100 final; all tasks retained, no library/outcome filtering or salt search. Protected columns were not requested/materialized, and final prompt rows were not converted to Python or reviewed. The opaque source file includes protected bytes and remains ignored under data/private; public development prompts also remain local. No candidate execution, label access, model/GPU/paid API calls or MBPP reserve/confirmation use.

All48 development Complete prompts parse and contain168 doctest fragments;69 fragments have nonempty expected text, across41 tasks. Seven tasks lack expected text, which does not automatically mean no useful assertion/check. Static review finds six example namespace/helper gaps, not six model errors. Full module inventory83 names, development53 including stdlib;35/48 development tasks declare modules beyond yesterday's NumPy/Matplotlib/PIL core plus host-stdlib inventory, which is only a static dependency hint. Do not count the other13 as runtime validated. Nine public-string escape SyntaxWarnings occurred during AST parsing; no execution/failure. All per-task public audits and caveats in runs/bigcode-public-enrollment-20261007 and docs/bigcode-public-enrollment.md. No new accuracy result.

Decision: do not copy MBPP public-failure routing by blindly running these snippets; missing helper/assets/namespace must not become a model-failure trigger. Next scientific batch should directly compare unconditional reasoning versus budget-limited iid on all48 development tasks, with a separately frozen non-oracle selector, costs, dependency/asset environment, scoring and missingness rules first. This changes the estimand from conditional routing and cannot be labeled replication of conditional +6.11pp. Avoid a large public-fixture reconstruction detour. Final100 IDs are protected; method/budgets/scorer are not yet frozen and no final-generation job has started.48/100 allocation does not establish adequate power: prospective final100 paired halfwidths approximately6.2/8.8/10.7pp at hypothetical discordance0.1/0.2/0.3. No resplitting to improve precision/results. No rerun of completed census or synthetic preflight.

Saved-only review completed20 checks on source/artifact hashes, ID ranking/membership and public counts; no blocking issue. Separate static review covers all48 development tasks, with bounded public excerpts and explicit non-runtime categories. Both reviews are same-family model-assisted, not independent human validation.59 contract tests pass; root audit verifies raw size/hash, source Git objects and unchanged original confirmation configuration without labels. Current batch complete; no new job is running or scheduled by this continuation.


## 2026-10-08 development-library preflight prepared

No live local Python worker or active recent GitHub Actions job found. GPU free8967 then8901MiB is below the unchanged9216MiB guard, so no model call starts. The next bounded batch validates the25 third-party roots declared by the fixed48 external development tasks plus a TensorFlow CPU backend; it does not execute benchmark programs or inspect hidden/final content.26 import probes,8 small synthetic API operations and2 separately reported asset checks run in the existing restricted Docker shape. Fixed versions, sole hash-verified Flask-Mail sdist exception and CPU TensorFlow distribution substitution are explicit. Known absent stopwords/Tesseract stay blocked_asset, never code failures or silently removed tasks.

Card and source freeze live in runs/bigcode-library-preflight-20261008. Limits:540s build,180s driver,210s container,15min job,2CPU/3GiB/512MiB tmpfs; one initial attempt and at most two documented engineering repairs, no paid API/GPU. Old synthetic sources/evidence remain untouched. This does not yet establish all48-task scorer readiness or any new model accuracy.

Chosen next scientific design is recorded in docs/bigcode-development-design.md: unconditional all48 paired strategy comparison; first nonempty/parseable/entry-point candidate selection; same format gate for reasoning; oracle availability separately diagnostic; all outcomes/costs retained, unknown evaluator outcomes bounded on the full denominator. First-valid is a weak baseline, and equal output ceilings are not equal compute. Exact generation/scoring protocol remains to be frozen after environment/asset validity. Reserve78, completed confirmation and external final100 remain untouched.


### 2026-10-08 library batch completed and audited

Protocol9a49292 preceded workflow37783663806, successful on its first attempt:26/26 imports and8/8 synthetic API operations pass;2/2 assets explicitly blocked (NLTK stopwords/Tesseract), no timeout/remaining child/OOM.82 installed versions exactly match pins, pip check passes, CPU TensorFlow and sole Flask-Mail sdist/wheel exception retain provenance. Same frozen Docker restrictions verified;126 saved-only checks and separate nonblind same-family result critique pass.66 host contract tests pass; historical confirmation hashes unchanged. Source/card/artifacts/analysis are in runs/bigcode-library-preflight-20261008 and docs/bigcode-library-preflight.md.

Cost: build57s, driver19.4237s,36 subprocesses, job span80s,0 model/GPU/API calls. Actions currency charge not queried. Warnings only version-attribute deprecation and oneDNN/CPU-feature messages; preserve numerical environment/tolerance caveat. No new accuracy, benchmark-ready or external-replication claim. No new final100/confirmation/reserve access. GPU8967/8901MiB observed before run remains a recorded below-guard deferral, not a prediction of future headroom.

Next: an asset-only bounded follow-up using these validated pins. Pin official stopwords/Tesseract engine/language files before acquiring; explicitly handle task655 offline download behavior without rewriting candidates. Then freeze real-task validity, unknown versus candidate-error attribution, numerical/time limits and full48 generation comparison. Do not rerun library/core/census batches or old saturated MBPP sweeps. First-valid is explicitly weak; final scientific protocol still pending. No further generation or workflow currently running.


## 2026-10-09 offline asset batch frozen

No live local Python worker or active recent Actions job; freeGPU8841MiB<9216 guard, no model generation. Freeze six synthetic asset checks: stopwords read, native offline download failure control, configured native local-index success, unknown-corpus rejection, Tesseract version/eng-rus-osd presence, fixed Latin OCR TEST123. Fixed Debian snapshot20240601 and nltk_data550b662; all official archive hashes/versions pinned. Russian package added before outcomes because exposed public1019 explicitly gives a Russian OCR example, but only file presence is tested. Original nltk.download implementation retained; local Downloader properties are an explicit environment adaptation. No task programs/hidden tests/final prompts execute or enter images.

72 host contracts and separate same-family static review pass. Existing82 pip pins held unchanged;6 cases120s total/20s each, combined build540s/container210s/job15min, unchanged2CPU/3GiB/network-none/read-only/nonroot Docker. One initial attempt plus at most2 documented operational repairs; reserve78/final100/confirmation untouched. Official2026 corpus snapshot is not claimed to restore2024 bytes. Global build watchdog may truncate unfinished-layer internal logs; completed-stage logs are printed in full. Card/config/source hashes and exact continuation in runs/bigcode-asset-preflight-20261009. Next dispatch once; no accuracy/readiness claim before or after these synthetic checks.


Asset attempt1 (37935433099, freeze21475d8) stopped at the builder compound environment guard before acquiring assets or running any of6 probes. Parent library image built. Exact failed guard clause was not logged; runtime /.dockerenv assumption in BuildKit is a hypothesis, not yet observed fact. All uploaded logs/original protocol retained in attempt-1; build65s,job68s,zero model/GPU calls. Amendment1 is limited to build-entry facts/identity validation; runtime isolation, assets, expected outcomes and budgets remain fixed.


Asset attempt2 (37936028204, freeze5185520) confirmed BuildKit dockerenv=false while other original guard facts hold; revised fixed-entry guard passed. Hash-verified20240601 metadata and signed apt update passed. Install resolution then failed: libgomp1 needs gcc-12-base12.2.0-14 but immutable base has12.2.0-14+deb12u1. No forced downgrade, package install or probe. Full emitted logs preserved in attempt-2; build68s/job71s. Only one repair remains: a transparently pinned newer index retaining every root asset version/hash and compatible with the base GCC; no scientific condition or runtime restriction changes.


Asset amendment2 statically verifies official20250901 snapshot has compatiblelibgomp1 while all5root asset records andlibtesseract5 retain identical version/arch/path/bytes/SHA. Only fixed-index metadata changes; no base/GCC downgrade or driver/probe/pip/corpus change. This consumes the last allowed repair; attempt3 will be preserved and ends this bounded batch regardless of success. Actual apt solve not yet established.


### 2026-10-09 offline asset batch completed

Final source722b5c5/workflow37936827034 passes6/6 fixed synthetic contracts. Native offline stopwords download returnsFalse; explicit local-index configuration returnsTrue with original API; unknown corpus remains rejected. English corpus198 words; Tesseract5.3.0 fixed Latin OCR TEST123 passes. eng/rus/osd hashes/presence verified, not Russian/OSD recognition. Both known missing assets addressed; no benchmark task, model score, final100, confirmation or reserve execution.

57 additional Debian packages, no existing dpkg changes/removals;82pip versions and same-build parent files unchanged. Parent Docker/pins were rebuilt, not reused as yesterday's identical image: Flask-Mail0.9.1 wheel hash differs across builds with the same source/build pins, cause unestablished. BuildKit root/_apt warnings retained; runtime remains restricted nonroot/network-none/read-only. Two failed attempts and their source/protocol/logs retained; no further retry. Total builds209s/job spans223s; final driver3.7059s nested within final84s job.0 model/GPU/API; Actions charge not queried.72 host contracts/199 saved-only audit checks pass; see analysis.json and docs/bigcode-library-preflight.md. Saved audit checks evidence consistency, not re-downloaded asset payloads.

Current batch complete. Next freeze the actual development scorer and all48 reasoning-versus-budgeted-iid generation, including exact prompt assembly, candidate gate, cumulative budgets/resume,240s official scoring timeout and unknown-outcome bounds; same-family design recommendations are saved but not a runnable protocol. Set upstream numerical env before TF import; October8 oneDNN1 probe is not scorer equivalence. Do not rerun library/core/assets/enrollment or old MBPP sweeps. Final snapshot:0 Python workers/0 running recent Actions, GPU8850MiB below9216 guard. This is preparation progress, not a new accuracy increase or external replication.

Publication boundary: two fresh GitHub API checks at finalization report private=false for the existing repository, unlike the heartbeat's private-target instruction. Source freeze722b5c5 was already pushed earlier; this final result batch has not been pushed. Save/commit locally, then obtain explicit public-publication authorization or verify restored private visibility before pushing. No visibility change was made. Evidence: remote-visibility.json.

Final saved-artifact critique found no blocking discrepancy; reviewer is same-family/nonblind and previously implemented builder, so partly self-review, not independent peer validation. All70 raw files across3 attempts were checked byte-identical in Git index. Batch is reviewed and retained locally pending the publication authorization above.

### 2026-10-09 private visibility restored and results pushed

User explicitly requested restoring private visibility and pushing recent content. GitHub PATCH private=true and a separate GET confirmed the existing repository is private. Result commit1ed15766e3dd395ecf17434961a55982ebbd085e was then pushed normally to main; ls-remote matched local HEAD. Publication blocker resolved; original public-state record retained, new evidence in remote-visibility-restored.json. This follow-up changes repository visibility and continuation records only; no experiments, model calls or protected-set access.


## 2026-10-10 external development generation freeze prepared

No Python experiment/active recent Action; private=true; freeGPU8849MiB below9216 guard. The known asset batch remains complete. New fixed48 BigCodeBench-Hard development comparison is implemented in scripts/bigcode_budget.py and configs/bigcode-budget-development.json:96 exact tokenizer inputs, commonT0.6/p0.95/k20,4096 output tokens per task/arm,one reasoning call versus<=32 budget-limited iid calls,first format-eligible selection. Both arms receive a first call per task before later iid rounds. Full generation ceiling1584calls/393216output tokens/7200 cumulative session seconds;300s soft call limit plus15s grace bounded by global deadline. First-valid is explicitly weak; no full-pool oracle or equal-compute claim.

First input preparation failed because code_prompt may stop at a function signature without a body. Failed source/config and error retained under preparation-attempt-1; no model call. Static scaffold parsing now adds a temporary pass only for locating the public target definition and returns the exact unchanged original prelude. Generated answers never receive this fallback. Successful preparation10.75s verifies all10 checkpoint/tokenizer hashes,96 inputs spanning185-1373tokens with no truncation,16 frozen source/data/config identities. Failed preparation time was not saved; total preparation time remains unknown.82 host contracts and118 saved consistency checks pass, including simulated checkpoint/seal and resource/crash boundaries. Six public-string escape warnings retained as observations, not candidate failures.

Run directory: runs/bigcode-budget-development-20261010. Same-agent second-pass critique records weak selector, finite48 cohort, potential unfinished calls and unvalidated model memory at new cap. This freezes visible generation and prospective scoring rules, not a finished scorer or accuracy result. The hidden scorer must still be implemented/tested/frozen separately, and selections frozen before any reference/test access. Planned scoring: four fixed12-task batches,<=144 reference/selected-program evaluations,<=9600 cumulative driver seconds,official240s/outer255s per program; no automatic retries or full-pool scoring. Unknowns stay in48 denominator. Native RLIMIT intentionally disabled in favor of unchanged Docker physical resource caps, numerical env fixed before imports. No final100/reserve78/confirmation access.

Next: commit and push this source/input freeze, run formal local GPU gate, and retain its actual outcome. If headroom remains insufficient, proceed with the fixed isolated scorer implementation rather than rerunning preparation or earlier preflights. No model inference or hidden scoring has occurred during preparation.

Freeze4f753f7 was pushed before the official generate entrypoint was invoked. All committed-source checks passed; actual resource check8849MiB<9216 returned deferred_insufficient_vram before model loading/session creation.0 calls/output/GPU generation; no hidden data. Launch logs and resource snapshot retained. Preparation is complete; experiment generation/scoring is not. Next independent work is fixed isolated scorer implementation/synthetic integration, without task labels; next GPU check may resume this exact CLI when headroom permits. Latest0 Python workers/0 active recent Actions; remote remains private.


## 2026-10-11 selected scorer synthetic integration complete

Initial0 local Python workers/0 active recent Actions; private=true; freeGPU8855MiB remains below9216. Existing generation untouched:0 model calls, no hidden task data. Implemented selected-program adapter using unchanged official evaluator and actual native240s/outer255s, full pinned library/asset stack, early numerical environment and original local-index NLTK downloader. Complete positive suite required; invalid reference blocks both candidates, completed no-selection differs from incomplete generation, candidate failure differs from outer/observer failure.

Freeze0c85f05 pushed before dispatch. First dispatch HTTP404 during new-workflow registration rejected, no job; one accepted dispatch38142153699 passed8/8 fixed synthetic tasks with16 program evaluations. Six new host contracts and148 saved-artifact checks pass. Driver58.3147s, build step103s, container step59s, job-step span166s; no paid GPU/API/model usage. Full raw outputs, source/image/package versions and first rejected request saved in runs/bigcode-scorer-integration-20261011. No experimental accuracy improvement or independent benchmark tasks.

Same-agent critique retains explicit gates: raw native timeout can conflate evaluator-child crash, so child-status attribution must be completed before real scoring; selection-seal validation/hidden transport and fixed four-batch aggregate remain unimplemented. Observer shares candidate process and is not adversarially tamper-proof. Successful synthetic integration is complete, do not rerun. Next implement those remaining launch gates without hidden access, or resume the exact existing generation CLI if>=9216MiB with no duplicate worker. Final100/reserve78/completed confirmation untouched.


## 2026-10-12 native child attribution repaired; seal/batch gates advanced

Initial no local Python experiment or active recent Action; private=true; freeGPU8855MiB<9216 unchanged. No generation/model/hidden data. Native child lifecycle comparison frozen at440298f, workflow38253520457 failed1/2 contracts: fatal exit7 was correctly unknown, but the upstream join still waited242.080s and exhausted the full-program allowance for the final reference. True deadline joined242.091s then parent-terminated exit-15. Both raw statuses were timeout. One reparented python process was observed/cleaned; inherited sentinel explains the stall plausibly but pipe ownership was not traced.

The sole allowed operational repair was frozen82243ea before workflow38255005315: repeated<=0.1s native joins plus exitcode observation under unchanged requested242s/native240s/outer255s. Original fixtures/expected outcomes, native source and resource ceilings unchanged. Final2/2 contracts pass in4 programs: fatal exit7 detected at0.505s with no parent termination; true deadline242.003s then exit-15.55 saved-artifact checks pass. All failed costs kept:7programs across both attempts,740.820807491s total driver,276s build steps,742s container steps,1028s summed job-step spans. No paid GPU/API/model usage; Actions dollar billing not measured.

Also implemented visible-only generation seal verification/recomputed first-valid decisions, committed-seal export, fixed4x12 enrollment and full48 unknown sharp bounds/paired task bootstrap with10000 replicates,seed20261010. Premature budget seals, changed sources/input/decisions, active journals and protected/reordered IDs are rejected. Actual current unsealed generation was rejected before export, no hidden loader invoked. Durable twelve-task kernel records each active program and prohibits automatic retries; incomplete budget retains unknown rows.19 new host contracts (7runtime,8seal/statistics,4fake-result batch tests) pass; no generated/test programs executed on Windows.

Run: runs/bigcode-scoring-gates-20261012. Same-agent critique accepts these finite gates, not a fully ready real scorer or accuracy gain. Native runtime join is an explicit adaptation despite unchanged upstream files. Remaining: frozen hidden projection/authenticated transport and one bounded literal container integration of the batch kernel/aggregate CLI before real labels. Do not rerun completed child/October11/library/asset preflights. Resume original generation only when>=9216MiB, no duplicate worker; final100/reserve78/completed confirmation untouched.


## 2026-10-13 real development generation resumed; literal batch integration complete

Initial local GPU headroom recovered to11944MiB (guard9216); no duplicate local worker or active recent Action. Original October10 frozen CLI launched on sourcecb0024e at13:00:28UTC, actual workerPID17248 (launcher15268). Model load succeeded. At13:17:46UTC:8 completed calls,15733 output tokens,921.75 recorded session seconds; generation remains running within unchanged7200s cumulative ceiling. This is a progress snapshot, not completed generation or accuracy. No guard/precision/sampling/selector change, paid GPU/API, or hidden access. Live journals are authoritative; do not relaunch whilePID/session is active. Persist/commit finalized generation and selections before scoring.

Separate literal batch source1fa6a7a/workflow38402499912 passed7/7 contracts first attempt,34 program evaluations. Pack/serialize/hash/unpack, nondefault solve entrypoint, exact reference concatenation,12-task kernel and full48 aggregate now compose in restricted Docker. Unscored36 tasks stay unknown; incomplete generation without selection unknown, completed no-selection failure. Synthetic bounds[-27/48,46/48] are a contract, not model performance. Driver108.6953s/build86s/container109s/job span198s;0 synthetic model/GPU/API cost. Concurrent real GPU usage is separate. Actions dollar billing and total host engineering time not measured.

Five host transport tests passed after one retained sandbox-tempdir PermissionError (unchanged source). Three literal Parquet projection tests pass. Actual unsealed export probe refuses before importing the hidden loader.146 saved-only checks verify raw artifact bytes, pinned sources,34 program records, package/isolation metadata and recomputed missingness. Same-agent nonblind critique; no independent review or adversarial tamper-proof claim. All evidence in runs/bigcode-batch-integration-20261013; no repeat needed.

Projection/export implementation is prepared but configs/bigcode-scoring-release.json stays explicitly closed pending committed generation seal and real four-batch launch freeze. Arrow filters returned development rows before Python materialization; shared physical Parquet pages may transiently decode other rows. We do not claim zero physical decode, and no actual projection happened. Next finite work: wire/freeze actual four-batch workflow and durable no-retry dispatch record, then process the sealed development outputs with existing tested kernel. Keep final100/reserve78 and completed confirmation untouched. No new accuracy/replication result yet.


## 2026-10-14 external development scoring completed; no observed gain

Original generation stopped normally at7198.047s:66calls/136521outputtokens,33tasks reached,15unreached; no resume after seal. Reasoning121327outputtokens/6452.906s, iid15194/654.125s. Reasoning22unclosed,11closed (3invalid first fence,8eligible); iid33eligible but no later sampling rounds. Generation and selections committed7ba3bbf before hidden projection. Same source freezes/precision/sampling/selector, no new model calls today.

Thin real launch added4 host contracts; all passed. Development-only projection returned48 rows after seal; shared-page decode caveat retained, no final rows returned/inspected/scored. Frozen payload and one-shot dispatchfa0ed8e; workflow38569088720 completed4/4 batches first attempt,88programs,386.461s combined driver/391s builds/803s summed job spans.152 raw archive files verified; classifications/journals/pins/isolation/aggregate audited. No paid GPU/API; Actions billing unmeasured. No scoring retries or evaluator/answer rewrites.

Full48 outcomes: reasoning3success/29failure/16unknown; iid9/23/16. Known pairs:1both correct,2reasoning-only,8iid-only,21both wrong;16unknown pairs include15unreached and1invalid reference(BigCodeBench/657). Full48 paired-effect bounds[-45.83,+20.83]pp, not a confidence interval or point estimate. Known32 subset3/32vs9/32 is descriptive only. No gain/external replication/equal-compute/best-of-N or faithfulness claim. All48 development tasks now exposed; final100/reserve78/oldconfirmation untouched.

See docs/bigcode-development-results.md and saved development-task-matrix.json/result-audit.json/scoring-cost.json. Next: freeze an answer-budget-reservation intervention with original/no-trace controls and full48 development coverage, using observed throughput to budget all arms including intended iid sampling. This is proposed, not launched. Do not rerun completed scorer infrastructure or extend old sealed generation. Forced closure is not presumed beneficial (earlier MBPP0/6 rescue). New work remains adaptive development; preserve protected pools.


## 2026-10-15 answer-budget experiment frozen and running

Initial no local Python experiment/active recent Action, private=true, freeGPU9502MiB>=9216. New run bigcode-answer-budget-20261015 addresses answer delivery on all48 already-exposed development tasks. Original one-call reasoning4096, no-trace single-shot4096, reserved thinking3072 then answer1024. Reasoning stops at first natural closing delimiter or cap/clock/EOS; forced closure when needed is recorded. Stage2 re-prefills prefix and resets RNG to fixed task seed, so this is a joint delivery-policy intervention, not pure compute/content causality.

Reuse65 complete/non-wall-censored first calls (32original+33no-trace); exclude only globally wall-censored original530 by execution metadata, not correctness. Existing parent evidence unchanged. New ceiling127calls/323584tokens/28800s(8h), same model/BF16/sampling/guard, no paid GPU/API. Four host contracts and literal end-to-end three-arm selection check pass; all48 scheduling/context/source hashes verified; full checkpoint fingerprints and old committed generation binding verified. Preparation43.265s. Source6658223 pushed before launch; actual worker20312 started13:08:32UTC, launcher16040. Model loaded and first reserved-prefix call began. No new accuracy result; never duplicate or resume old sealed generator.

Budgeted iid pool remains an unresolved P0 question; this no-trace control is single-shot. Cached/new costs and cross-date latency limitations separate. Existing scorer worker/environment reused; three-arm batch transport still needs review after generation seals under the prospectively bounded192program/13200s plan. No new synthetic dependency/preflight cycle. Final100/reserve78/confirmation untouched. Follow new continuation-state.json; keep all48 and all failures/unknowns, no automatic retries.


## 2026-10-15 interruption and reviewed recovery

User requested checkpoint continuation, completed scoring and private push. At15:05UTC the original worker20312 was absent; Windows last boot14:58:12UTC.31 durable calls/54464 output tokens, with unmatched call32 (BigCodeBench/509 reserved_answer). No normal seal/failure. Exact loss cause/time/tokens unknown. Original files/journals preserved byte-identically. Reviewed recovery skips only lost call32 permanently (unknown reserved outcome), charges input3610 and output[0,1024], continues95 never-started calls. No automatic retry, no new8h budget: absolute deadline21:08:32.140130UTC includes all downtime/review/reload. This is a documented two-session operational deviation. Six CPU recovery contracts pass; all48/144decisions retained. No new accuracy result or hidden access. See recovery-01/recovery-review.json.

Recovery source2f03bd1 was pushed before launch. Actual worker20824 started15:13:37UTC, launcher21140, freeGPU10272MiB; remaining original budget21294.888s. First new continuation record persisted, proving restart beyond the interrupted key; no lost-call retry. Three-arm scoring adapter9/9, saved-result analysis5/5 and bounded completion handoff8/8 literal/mock tests passed; native stack unchanged, no new container preflight. Completion handoff is prepared to seal/commit, score once in four restricted batches, audit both matrices/costs and push to the verified private origin. Actual scores remain pending.


## 2026-10-15 answer-budget scoring attempt and evidence audit

original: 4 success/43 failure/1 unknown; no_trace: 12 success/35 failure/1 unknown; reserved: 11 success/34 failure/3 unknown. reserved_minus_original: 7 known wins/0 losses; full48 bounds [12.50,20.83] percentage points. reserved_minus_no_trace: 6 known wins/7 losses; full48 bounds [-4.17,4.17] percentage points. All48 scoring rows received. All48 retained, interrupted509reserved unknown; reused65 controls. Adaptive exposed development, not independent replication or equal compute/content causality. Bounds are identification bounds, not confidence intervals; bootstrap endpoint sensitivity is separate. Costs include interrupted-call bounds and both sessions. See docs/answer-budget-results.md and runs/bigcode-answer-budget-20261015/development-analysis.json. Original final100/reserve78/confirmation remain protected. No automatic model/scoring retry or additional experiment.


## 2026-10-16 saved-evidence cost and stopping audit complete

No local Python experiment or active recent Action; private=true. Frozen audit source bf7ffc2 verified 14 parent source bindings and the committed generation seal, then analyzed all 48 exposed development tasks / 65 cached + 126 recorded new calls. CPU diagnostic took 3.347s; zero new model calls, program executions, hidden labels or paid GPU/API usage. One lost call retains input3610, output[0,1024] and unknown runtime. Existing scoring is complete (workflow38788380358); no resume/retry of that batch.

All 48 native no-trace outputs reached EOS by 819 tokens; none reaches1024 and none shares the reserved answer seed. A new standalone1024-cap/seed run would not isolate an observed binding budget. Reserved all-attempt output160258..161282 versus no_trace21520 gives7.447..7.495x; repeated prefill inputs and failed/truncated costs remain charged. Recorded model-call seconds ratio12.349 excludes lost runtime and mixes task/date/runtime cohorts, so is not complete or causal latency. Fresh original16 calls include12 soft wall stops; cached32 involve different tasks/dates. Reserved answer allocator peak12.865GiB exceeds device-capacity reference but does not establish physical residency, spill, OOM or a slowdown cause.

Accuracy/matrices are unchanged: original4/43/1, no_trace12/35/1, reserved11/34/3 (success/failure/unknown); reserved7 known wins/0 losses versus original,6/7 versus no_trace. The delivery gain over original remains, superiority over direct answers is unestablished. Post-hoc audit informs the next decision, not an additional scientific accuracy result. See docs/answer-budget-cost-audit.md and runs/answer-budget-cost-audit-20261016.

Next proposal: saved-prefix versus length-matched filler plus exact-deletion empty anchor on all48, same answer seeds/cap, maximum96 new calls/98304output tokens/4h; not runnable or launched. Freeze token-level boundaries, scoring and cumulative budgets before any run. Keep cached costs and old509/1039/657 unknowns, do not filter by correctness/closure. Filler prefill is not serial compute and repetitive OOD text remains a confound. No new dependency preflight, cap/seed sweep or protected final100/reserve78/confirmation consumption. Budgeted iid comparison remains unresolved P0.


## 2026-10-17 paired trace-content protocol and inputs frozen

Initial no local Python worker or active Actions under explicit queued/in_progress/waiting/pending/requested filters; private=true; freeGPU9616MiB>=9216. Prepared all96 exact control inputs on the same48 exposed development tasks,47 saved answer inputs/selections replayed, lost509 input hash verified without retry. Actual opening<think> newline is generated, not in the public base; preserve its two IDs and original closing policy. Period token13 replaces only body IDs for filler, empty deletes only body. Body lengths1498..3070,9natural/39forced, no task/closure/correctness filtering. Reuse cached anchor including oldunknowns; no model calls or hidden export during preparation.

New bounded batch:96calls/98304output tokens, same answer seeds/BF16/sampling, strict14400s including loading/finalization with30s reserved for closure,300soft/15grace,guard9216,zero paidGPU/API,no retries. Primary saved-prefix vsfiller; secondary vs exactempty; full48 3x3 matrices/unknownbounds/bootstrap fixed. Saved text may include copyable code/answercues; repetitive filler OOD, prefill is not serialcompute, cached date/runtime and softstops remain alternatives. This does not replace budgeted-iid P0 or prove faithfulness.

26 relevant literal/mock contracts pass(7generation,9scoring,10completion); initial root test command omitted PYTHONPATH and failed before tests, retained with corrected invocation. Preparation14.656s(in wrapper15.438s),9 SyntaxWarnings preserved. No repeated library/container preflight. New isolated scorer uses unchangednative stack,4x12/max144programs/9600driverseconds, no cachedanchor rescoring;657reference staysinvalidwithoutretry. Source/card/cache hashes release ready; committed generation seal remains required before existing48hidden-cache export. One-shot completion supervisor can seal/commit, dispatch once, audit matrices/costs and privately push; no future experiment autochain. Result pending, final100/reserve78/confirmation untouched. See runs/bigcode-trace-content-20261017/continuation-state.json and experiment-card.md.

Source freeze5ad778a pushed before launch. Actual local worker47256 (launcher41832) started13:11:10UTC, deadline17:11:10UTC; formal guard9613MiB passed, model loaded and first fixed filler call began. Completion PID8232 is waiting for this seal; do not duplicate either process. It will commit decisions before cache export and run one isolated scoring dispatch, then record/push results or preserve failure without retry. Source/input freeze and launch records are pushed; no new score yet.

## 2026-10-17 agent handoff: interruption discovered, no new scores

User requested a portable research handoff for another collaborating agent, including methods, results, autoresearch and skills. At2026-10-18 01:47:58UTC (New York October17), actual process inspection found neither worker47256 nor completion8232 and no Python process. Last host boot19:33:56.5UTC was after launch and original17:11:10.307393UTC deadline; exact process exit time/cause remains unknown. Current raw journals still say running/waiting and are preserved byte-for-byte.51/96 complete records,22043output tokens: empty26/12037tokens, filler25/10006tokens. Unmatched active intent BigCodeBench/963 filler seed1869788463 input3338/output unknown[0,1024];44 other calls never started. No decision-freeze/failure/sessions/score-inputs. No new scoring or accuracy/matrix conclusion. Latest completed scientific outcomes remain October15, with October16 cost diagnosis only.

Read-only GitHub check at01:49:15UTC confirms private=true, zero queued/in_progress/waiting/pending/requested Actions; latest score38788380358 remains completed. Snapshot and27 raw run-file SHA256 bindings are in docs/agent-handoff/status-20261017.json and runtime-observation-20261017.json. This documents failure state, not a new recovery seal. Do not restart old generator/helper, silently retry lost keys, remove locks, or reset the expired4h ceiling. Next is a separately reviewed partial-seal/missingness path, preserving all48 and lost-cost uncertainty, before any scoring. No protected data, model calls, generated-code execution or paid compute in this handoff task.

HANDOFF.zh-CN.md now collects history, quantitative results/matrices, current protocol and interruption, environment, protected cohorts, read-only commands, next decisions and one-runtime-owner parallel collaboration. skills/codegen-research/SKILL.md is an explicit repository-local adapter, not a global installation or new permission. docs/agent-handoff/skills-catalog.md and skills-inventory.json preserve all27 currently advertised SKILL.md entrypoints with source paths/SHA256; plugin dependencies/tools/credentials are not bundled. Global skills and the existing heartbeat are unchanged. Upstream snapshots are reference evidence; future improvements go in the project adapter/program or new reviewed versions, never hash-bound history. AGENTS/program/README point to the current handoff so dated running narratives do not trigger duplicate work.

Incoming-reference addendum: an untracked docs/autoresearch-integration-20261017.md appeared during handoff preparation. Ownership was not established; original left untouched. A byte-identical snapshot and provenance are included under docs/agent-handoff/incoming-references so the collaborating agent can see this new proposal. Its external factual claims/method suggestions were not independently verified in this handoff and are not endorsed as established project results or executable authority. No associated installation or experiment was performed.

## 2026-10-17 portable research skills configured

User requested local/private setup that another agent can use to continue Codegen research. Added four original project adapters (research-landscape, experiment-design, evidence-review, paper-synthesis), connected to the existing codegen-research skill and harness. AGENTS/HANDOFF now lead to docs/research-agent/START_HERE.zh-CN.md, an explicit skill registry and six-item manual task queue. No automatic loader, new scheduler, heartbeat migration or upstream runtime installation is implied. The original integration source map is now included by its author; its earlier incoming-reference snapshot remains unchanged.

Pinned selected ARIS, AREX, VeriHarness and AI-Scientist-v3 texts to full upstream commits, preserving twelve source/license files and SHA256/byte counts in upstream-lock.json. These are reference snapshots, not executable project instructions or reproduced paper results; AREX CLI subcomponent licensing remains outside this minimal snapshot. Project adaptations preserve the existing scientific protocol and scorer.

Static validation passed: five skill frontmatters,38 local skill links,six queue tasks,twelve source snapshots,83 unchanged frozen/historical bindings. Three negative checks reject altered snapshots, cyclic dependencies and paths outside the repository. See docs/research-agent/validation.json. A fresh agent using only repository context loaded the skills and independently recomputed saved evidence: October17 51/96 complete calls/22043output tokens, with1 lost and44 unstarted; October15 S/F/U and October16 cost findings agree with existing reports. Its activation-audit.json records exact artifacts and limitations, including live runtime/Actions NOT_VERIFIED for that trial. This demonstrates usable handoff and saved-data analysis, not new scoring or independent scientific replication.

Separate read-only remote observation at2026-10-18 02:03:09UTC confirmed private=true,main7d43e99 and zero queued/in_progress/waiting/pending/requested Actions; no Python process was found during setup host inspection. These observations do not reserve runtime ownership. No model/API calls, candidate execution, hidden-data access, new scoring, protected-cohort exposure or experiment changes occurred. Next research action remains a new reviewed interruption-disposition/partial-seal design, followed by a narrow compatible adapter if accepted; the old expired generator/helper must not restart. This setup deliberately ends at a concrete, transferable research entrypoint.

## 2026-10-18 harness and skills optimization (branch claude/harness-optimization, pending review)

User asked the new thread to take over, read everything, and optimize the autoresearch harness and skills before research resumes; after a review report the user chose to implement all three groups (A current interruption, B harness generalization, C skills/docs). No experiment ran, no model call, no frozen file edited; October17 original files re-verified byte-identical against docs/agent-handoff/status-20261017.json.

A. `scripts/run_state.py classify bigcode-trace-content-20261017` recomputes 51 complete (filler 25 / 10,006 output tokens / 6,193 s; empty 26 / 12,037 / 524 s), 1 attempted-lost (BigCodeBench/963 filler, input 3,338, output 0–1024 unknown), 44 never started. `scripts/trace_content_recovery.py propose` wrote `recovery-01/interruption-seal.json` and `recovery-01/recovery-review.json` (status proposed_pending_review, bound to 27 original hashes). `seal` is implemented but not run; it requires the user to set reviewed_interrupted_partial_seal with reviewer and authorization. `trace_content_score.verify_generation` now falls back to the reviewed partial seal; analyze/finish consume `seal`/`session`/`mode`; missing controls score `unknown` in the denominator.

B. New `src/verifier_study/journal.py`, `src/verifier_study/bounded_session.py` (lock, session-active, active-call, 15 s heartbeat, failure record, no retries), `scripts/launch_bounded.py` (records worker exit; writes failure.json when a crash left none), re-entrant `finish_trace_content.py` (claim_handoff by live PID; idempotent export/intent/dispatch, never dispatches twice). `scripts/run_tests.py`, pyproject/conftest, `.github/workflows/unit-tests.yml`: 192 CPU contracts pass (1 unittest skip, 2 dependency skips). `state/current.json` is the machine-readable state; `check_research_setup.py` validates it and the registry commands.

C. Six skills (new interruption-recovery) at version 2 with shared boundaries in codegen-research; registry schema 2 with commands/writes. 13 upstream sources pinned (105 files) by `scripts/pin_upstream.py` from `configs/upstream-sources.json`; comparison in docs/autoresearch-landscape-20261018.md: nothing on the list runs on the 12 GB Windows host, four mechanisms transfer, none supplies the missing P0 controls. Dated AGENTS/program sections moved to docs/history/. Scoring release re-frozen with the 5ad778a copy archived as configs/trace-content-scoring-release-v1-20261017.json.

Open for the user: review recovery-review.json; decide the daily heartbeat automation; approve one scoring dispatch of the 51 saved calls; later a new run id for the 45 missing controls if still wanted.

Decision 2026-10-18 02:47 UTC: the user chose to pause the daily heartbeat automation from the original chat (single-executor rule). Recorded in state/current.json; its last run time and written files are still to be posted and reconciled before the seal.


## 2026-10-17 paired trace-content scoring attempt and evidence audit

saved_prefix: 11 success/34 failure/3 unknown; filler: 2 success/22 failure/24 unknown; empty: 2 success/23 failure/23 unknown. saved_prefix_minus_filler: 4 known wins/2 losses; full48 bounds [-31.25,25.00] percentage points. saved_prefix_minus_empty: 4 known wins/2 losses; full48 bounds [-29.17,25.00] percentage points. All48 scoring rows received. All48 retained; saved-prefix509/1039/657 unknowns unchanged. Filler and exact-deletion empty use paired answer seeds; repetitive filler is OOD and prefill does not match serial compute. Adaptive exposed development, cached anchor across dates, not independent replication or faithfulness. Bounds are identification bounds, not confidence intervals; bootstrap endpoint sensitivity is separate. All cached/new and interrupted costs retained. See docs/trace-content-results.md and runs/bigcode-trace-content-20261017/development-analysis.json. Original final100/reserve78/confirmation remain protected. No automatic model/scoring retry or additional experiment.


## 2026-10-22 iid pool c1 scored and closed

Run `bigcode-iid-pool-20261018-c1` sealed by the owner (cb18ed2), scored once (iid-pool-score.yml run 39197286956: 436 programs, 1,663.8 driver seconds, 389 of 393 unique candidates ran). The cloud session could not reach the artifact store, so `.github/workflows/import-iid-pool-scoring.yml` (PR #8) imported the 8 batches, ran `scripts/analyze_iid_pool.py` and pushed the results (run 39727660728, audit passed); a local re-audit reproduced the aggregate. Scoring release re-frozen beforehand to bind the c1 config and card (PR #7).

Result on dev48 at a 4096 output-token ceiling: S2 12/48 vs reasoning `original` 4/48 (2 wins, 10 losses); S2 = S1 = single-shot `no_trace` (12/48); oracle 18/48. Per the card's frozen rule, the value is in the pool and non-executing selection cannot reach it, so the next step is an execution-evidence selector on the fixed pool with no new generation. Caveat: reasoning is cap-starved at 4096 and the October15 `reserved` arm (11/48) is close to the pool. Claims and verdicts: runs/bigcode-iid-pool-20261018-c1/claim-review.md.


## 2026-10-22 execution-evidence selector on the c1 pool (null)

Card `runs/bigcode-iid-evidence-20261022` (PR #10) ran once in Actions (run 39729887433): every unique eligible c1 program was probed on its task's public docstring examples inside the restricted scorer. E1 13/48 vs S2 12/48 (2 wins, 1 loss; bounds 0.00 to 4.17 pp): null under the frozen rule. E2 (behaviour vote only) 12/48. The oracle stays at 18/48. Per the card, the next choice goes to the owner: model-generated tests on the fixed pool (GPU) or external replication of the P0 result.


## 2026-10-22 8192 comparison written and frozen (not launched)

The owner chose option A from `docs/replication-options-20261022.md`: same model, both arms raised to an 8192 output-token ceiling on dev48. Card `runs/bigcode-cap8192-20261022/experiment-card.md`: one thinking call per task with the October15 `original` input and seed at 8192, against the sealed c1 pool continued to 8192 with the same selectors; primary contrast `reasoning8192 − s2_ast_cluster`. Generation runs over at most 5 bounded sessions (about 3 expected) on the Windows host (`scripts/cap8192.py`), task-major, lost calls charged and never reissued, a memory/speed guard for the October17 spill. Scoring and analysis run once in `cap8192-score.yml`. Nothing runs until the owner says to start and approves session 1.

## 2026-10-22 campaign runner, host GPU benchmark, 8192 Amendment 2

PR #13 added `scripts/campaign.py` (one owner approval runs the probe and every session, pushing progress to `campaign/bigcode-cap8192-20261022`; card Amendment 1) and `scripts/gpu_benchmark.py`. The owner ran the benchmark once (`runs/gpu-benchmark-20261022/benchmark.json`, read in `docs/gpu-benchmark-20261022.md`): baseline 26.4 tok/s at batch 1; the growing KV cache spills late in an 8,192-token decode (last segment 1.9 tok/s) while a static cache stays at about 12.4 tok/s with flat memory. By the pre-registered rules, Amendment 2 gives thinking calls a static cache, raises the start floor to 10,752 MiB free, and rejects batched pool sampling. Next: the owner signs `campaign.py approve --by Junwei` and starts `campaign.py run` under keep_awake.
