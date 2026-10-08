# Claim ledger

Updated 2026-09-11. Distinguish observation, hypothesis and unfinished work.

| Claim | Evidence | Permitted wording |
|---|---|---|
| New research repository exists | Private remote, commits and Actions verified | Built and versioned a research harness. |
| Local 4B BF16 inference is feasible | 80 candidates + 20 test responses; peak 8.08 GiB | Ran Qwen3-4B locally on an RTX 5070 Ti Laptop. |
| Linux audit changes historical results | Same 134 candidates; 7 changed labels; historical test 75→82/100 | Evaluator-dependent label differences, not model improvement. |
| Old entropy metrics remain unchanged under Linux | Recomputed with fixed scores/acceptance; AUROC 0.5984→0.6240 | Label correction changes historical metrics, not model capability. |
| All seven historical discrepancies are causally explained | Two queue and one integer-logging mechanism reproduced in Linux; two gate restrictions reproduced; two timeouts unresolved | Report the mechanisms and platform limitation separately. |
| New generated-test selector improves accuracy | Not established: raw/filtered 10/20, same as first | No observed benefit in this development pilot. |
| Conditional extra generation improves this development pilot | Baseline 12/20; non-thinking repair 13, reasoning repair 16, reasoning resample 17; all six public-failure triggers retained | Observed development gains with additional generation; report full cost and independent confirmation pending. |
| Feedback repair is the best use of reasoning | Reasoning repair 16/20 versus reasoning resample 17/20; equal call caps, different realized cost | Feedback superiority is not supported by this pilot. |
| The 17/20 result generalizes | New 40-task transfer: reasoning 33/40 vs baseline/nonthinking 32/40; one rescue, no feedback advantage | Development effect is smaller on new tasks; no confirmed 25-point gain or production accuracy estimate. |
| Independent confirmation is complete | Frozen 180-task final score: reasoning 118/180 vs nonthinking/selected 107/180; 11 wins, 0 losses; exact p=0.0009766 | +6.11 percentage points on this held-out split; unequal compute, one model/benchmark/seed schedule. |
| Frozen decisions survive separate scoring | 52 development evaluation records and 200 frozen decisions exactly match in score-frozen validation | Validated separated visible-evidence and immutable-decision scoring paths. |
| Selection fixes the new cohort's errors | First, tested selectors and oracle all 32/40; no mixed-correctness candidate pools | No selector gain on this realized 40-task pool; generation remains the limiting factor. |
| Public-failure routing reaches all incorrect programs | Only 3 of 8 incorrect selected programs fail public examples | At most 35/40 under this frozen trigger, even with perfect new answers on triggered tasks; not achieved performance. |
| Recorded generation time is stable GPU throughput | 5,235.82 wall-seconds includes one 4,089.06-second, 20-token call with unestablished cause | Report raw wall-time and anomaly; no active-GPU or serving-latency claim. |
| Public tests beat first candidate generally | Only one pilot rescue | Public examples rescued one of 20 pilot tasks. |
| Execution consensus improves selection generally | Frozen development comparison: 11/20 versus 10/20 first; one rescue | Input-only consensus rescues one inspected development task. |
| Public-first consensus is proven better | Original adaptive pool 12/20; unchanged policy on temperature 1.0 pool 11/20; first remains 10/20 | Development behavior is sampling-dependent; no general improvement established. |
| Removing duplicate-code votes helps | Unique-code variant returns 10/20 versus ordinary consensus 11/20 | Deduplication removes the useful vote margin in one case; no universal conclusion. |
| Temperature diversity experiment has run | Completed 80 new candidates with paired seeds; 3,536 output tokens, 178.16 generation seconds | Temperature-only intervention completed locally with reused tests. |
| Higher temperature improves useful diversity | Distinct source count 30→32, all-identical tasks 13→14, oracle unchanged 12/20 | Slightly more source variants did not increase oracle availability in this run. |
| Static filtering detects incorrect tests | All reference rejections survive | Current filters miss semantic defects. |
| Assertion normalization improves correctness | Recovers 40 assertions; no selection gain | Fixed a format failure without demonstrated correctness gains. |
| Abstention controls risk usefully | Returns 0/20 | Fixed rule is unusable; calibration unfinished. |
| Reference-rejecting tests are all wrong | Post-hoc AI-assisted audit: 22 wrong expectations, 11 specification issues, 1 hidden-domain mismatch; not independently human-reviewed | Present provisional categories and rationales, not definitive labels. |
| Work is novel / conference-ready | Completed confirmation but direct prior art and no full nearest-work reproduction or broad external validation | Reproducible research prototype with a confirmed split-level gain; no novelty/SOTA or acceptance claim. |
| System is deployed / used by others | No deployment or external users | Runnable harness and saved-evidence CLI. |
| Results generalize to data-science workflows | Not tested | DS transfer is planned. |
| All resume metrics verified | Not done | Treat resumes as background. |

Evidence: `runs/`, technical report, experiment log. Never describe inherited generations as new calls or oracle/reference filtering as deployable. Confirmation scoring is complete; calibration and reserve remain unused.

2026-09-12 update: expanded-routing and full-public-pass tie acceptance remain 33/40 on development, with no extra rescue. Screening recall improvement is not an accuracy improvement. See report v0.8.

2026-09-12 budget update: increasing the reasoning cap from 2048 to 4096 on the same three development triggers leaves accuracy 33/40 and incomplete responses 1/3 in each arm, while output cost rises from 4,580 to 6,628 tokens. This underpowered comparison is inconclusive about the method; the frozen 180-task confirmation result remains unchanged.

2026-09-13 concise-instruction update: same2048 cap and seeds, all40 development tasks, three public-failure triggers. Concise32/40 versus original reasoning33/40;0 additional wins,1 loss;3991 versus4580 output tokens,1/3 incomplete each. Cost reduction is not an accuracy improvement; this underpowered comparison is inconclusive about general effectiveness. Full evidence in docs/development-concise-ablation.md.


2026-09-13 interpretation correction: this small development ablation is underpowered and inconclusive about general superiority or futility. Observed counts remain valid. The budget and concise comparisons have only three paired triggered tasks; the routing study has six triggers, of which only three are newly added. The full40 denominator describes pipeline accuracy, not40 independently treated tasks. Historical no-gain language must not be read as falsification. Former calibration is now reassigned to development under split-manifest-v2.json; no new generations have been made on it.

2026-09-13 v0.9: completion11/15 versus0/26 is descriptive post-treatment grouping, not causal effect. Actual31.22x token ratio stays;8.22x is completed-subgroup accounting only. No demonstrated4x optimization or CoT faithfulness result. Former calibration is now development under split v2; old statements about unused calibration are historical. New experiments remain planned.

2026-09-13 direction v3: content-versus-compute is now the research question, not a proven causal claim.118/180 remains motivating evidence. No external replication or trace intervention has run. Reserve policy is standing; mechanism ratios, filler controls, censoring and cohort diagnostics carry the limitations in direction-v3. No verified contamination or code-domain novelty claim.

2026-09-16 matched-output-ceiling development comparison:77/100 reasoning versus72/100 baseline and independent nonthinking sampling;5 wins0losses on14 triggered tasks. Reasoning uses18241outputtokens;879 nonthinking calls use28672outputtokens and95892inputtokens. This is adaptive development evidence with unequal realized compute, not independent confirmation or content causality. Post-hoc nonthinking oracle pools have0/14 correct candidates. See docs/matched-budget-development-results.md.

2026-09-20 cohort audit:reassigned60 baseline66.67% lies between additional40 80% and historicalconfirmation59.44%. Seed-rule/runtime checks pass; measured prompt lengths are similar. This descriptive audit does not prove exchangeability, absence of contamination, or a broken split. No outcome-driven reshuffle justified.

2026-09-23 entropy diagnostic:out-of-fold routing detects4 additional development errors at16 extra triggers, including12 correct baselines. Recall64.29% vs50%,precision60% vs100%; matched random distribution contains the entropy count. This is detection only, not rescue or reliable superiority; no reserve experiment warranted.

2026-09-24 external enrollment census:1055 unique metadata rows in the pinned LCB snapshot end2025-04-06;0 satisfy the prospective2025-05-20 date bound. This establishes snapshot ineligibility for that window, not model accuracy, contamination or an external negative result. User-authorized JSON metadata projection did not decode or use private-test payloads. Research-agent Markdown integration is a workflow change, not improved task performance or reproduced autonomous-science research.

2026-10-01 temperature budget control: changing only iid temperature0.7→1.0 gives72/100 in both arms,0 wins/0 losses on14 treated tasks. Task/code variants rise48→53, but new candidate-oracle availability remains0/14. No observed rescue in this setting; no general sampling refutation or equivalence claim. The saved[0,0] paired bootstrap is degenerate because all observed differences are zero, not proof of zero uncertainty. Reused reasoning77/100 is not a fresh replication. See docs/temperature-budget-results.md and the saved-evidence audit.

2026-10-04 paired trace replay:56 new answers on the same14 exposed tasks. Observed5/14,half4/14,no-trace1/14,filler1/14. Primary observed-versus-filler4 wins/0 losses is preliminary context-dependence evidence; the exploratory positive bootstrap bound does not establish confirmation (only4 discordant pairs; separate post-hoc exact sign diagnostic0.125). All14 observed-replay correctness outcomes equal the original source outcomes: no demonstrated system accuracy gain. Six incomplete sources now give6 parseable answers but0 correct under forced observed-trace closure; do not generalize beyond this small batch. Mbpp/777 succeeds only without trace. Post-hoc union6/14 is oracle coverage, not selected accuracy. No faithful-reasoning proof, equal-compute claim, safe50% truncation threshold, causal content percentage or new held-out result. See docs/trace-replay-results.md for the full matrix, saved-only audit and unresolved filler-naturalness/seed controls. Reserve untouched.

2026-10-05 local semantic edits: original/paraphrase/single-fact-error each5/14 at both fixed seeds,10/28 total answers but14 independent tasks. No correctness discordances or system accuracy improvement. Task-bootstrap[0,0] is degenerate, not equivalence. Paraphrase alters code strings2/28; error3/28; neither proves semantic change or injected-error adoption. Retained later reasoning/code can override an early edit, unlike a regenerated-continuation experiment; no faithfulness/unfaithfulness conclusion. Nonblind same-family annotation/review and public-spec ambiguities remain limitations.70 new calls,14 reused answers, all costs retained. See docs/trace-edits-results.md. Stop local-edit/seed sweeps; no reserve/confirmation exposure.

2026-10-05 BigCodeBench-Hard metadata preflight: anonymous fixed-version metadata/file HEAD accessible; v0.1.4 lists148 tasks, while740 displayed rows aggregate five versions. No task rows, references, tests, generation or evaluation accessed. It is a2024 selected subset of Full, not a post-Qwen-checkpoint or contamination-free evaluation. Ungated access resolves a route to cross-domain replication, not evaluator readiness or a scientific result. See docs/external-bigcode-preflight.md; deployment/fixtures, public-field projection and frozen enrollment remain pending.


2026-10-06 external evaluator engineering:14/14 fixed synthetic contracts and timeout-environment TypeError probe pass under a pinned minimal Python3.10.22 Linux environment after two documented operational repairs. Empty/all-skipped raw passes, in-test timeout as raw fail, and top-level-timeout orphan cleanup are measured diagnostic behavior, not benchmark accuracy. Upstream source unchanged; short timeout/count observer are explicit synthetic overrides. No actual external rows, labels or model calls; no claim all148 tasks are supported, contamination is absent, or the prior accuracy gain externally replicated.53 host contract tests and saved-only artifact review pass; all failures/costs retained. See docs/bigcode-synthetic-preflight.md.


2026-10-07 external public enrollment:148 unique Hard v0.1.4 IDs prospectively assigned48 development/100 final by fixed ID hash, with no outcome/library exclusions. Development static audit finds48 prompts with168 doctest fragments;69 expected-output fragments across41 tasks,7 without nonempty expected output and6 public example namespace/helper gaps. These are specification/portability observations, not correctness labels or valid-test counts. Public metadata and development prompts only; protected columns unrequested, final prompt rows unreviewed, whole source bytes retained opaque/ignored.59 contract tests pass. No model generation, accuracy improvement, external replication, final scoring or reserve use. Next proposed all-task development contrast changes the original conditional estimand; final policy/scorer still pending. See docs/bigcode-public-enrollment.md.


2026-10-08 library preflight:26/26 imports and8/8 synthetic API operations pass under the pinned restricted CPU image;2 asset checks are blocked (stopwords/Tesseract).82 distribution pins, provenance/isolation and126 saved-only checks verify;66 host contracts pass. This is an engineering dependency result, not48-task evaluation readiness, improved model accuracy or external replication. No real-task labels/candidates or model calls. Future scoring must distinguish missing environment prerequisites from candidate-created bad imports and account for oneDNN/tolerances. See docs/bigcode-library-preflight.md.
