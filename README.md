# Reasoning Content and Computation in Code Generation

**Agent handoff:** [Chinese research handoff](HANDOFF.zh-CN.md), [portable project skill](skills/codegen-research/SKILL.md), and [all current skill entrypoint snapshots](docs/agent-handoff/skills-catalog.md). October17's content-control run is interrupted at51/96 saved calls, with no seal or new scores; the old running flag is stale and its original deadline has passed. Review partial sealing/missingness before any scoring; do not restart the old generator/helper. Latest completed accuracy remains the October15 comparison below. [Observed status](docs/agent-handoff/status-20261017.json).

**Motivating evidence: frozen 180-task confirmation complete.** Conditional reasoning resampling reaches **118/180 (65.56%)**, versus **107/180 (59.44%)** for selected baseline and nonthinking resampling: **+6.11 percentage points, 11 rescues and zero observed regressions**. The prespecified exact paired test gives p=0.0009766; bootstrap 95% interval [2.78, 10.00] points. Both extension arms make 41 calls, with substantially different token costs. Small development routing, cap and prompt ablations are underpowered and inconclusive; no additional gain was established. See [report v0.9](reports/technical-report-v0.9.md) for matrices, costs and limitations.

**Research question:** when does additional serial reasoning contribute useful information beyond additional computation?

**October4 paired context pilot:** on14 already-exposed development tasks, observed-trace replay answers5/14 correctly, half-trace4/14, no-trace and equal-token filler1/14 each. This is preliminary context-dependence evidence, not a system accuracy gain or causal-faithfulness proof. Forced closure makes all6 originally incomplete traces produce parseable answers but rescues0/6. See the [paired matrix, costs and small-n critique](docs/trace-replay-results.md).

**October5 local-edit control:** original, paraphrase and single-fact-error conditions each score5/14 at both fixed answer seeds, with no paired correctness changes. Retained later reasoning can override a local error; this is a robustness pilot, not a faithfulness conclusion. [Results and costs](docs/trace-edits-results.md). The external evaluator and all48 development scoring are now complete; see the dated result below.

**October14 external development result:** the fixed two-hour generation run reached33/48 tasks. Isolated scoring gives reasoning3 successes/29 failures/16 unknown versus nonthinking9/23/16; known pairs2 wins/8 losses. No observed accuracy improvement. Full48 paired-effect bounds span[-45.83,+20.83]pp; the unfinished iid pool is not a completed best-of-N control.22/33 reasoning attempts never closed the thinking delimiter;3 more failed the fixed format gate. [Full matrix, missingness, costs and next decision](docs/bigcode-development-results.md). Final100 and reserve78 remain protected.

**October15 completed answer-budget comparison:** on all48 exposed external development tasks, original reasoning gives4 successes/43 failures/1 unknown; direct no-trace answers12/35/1; reserving1024 answer tokens after up to3072 thinking tokens gives11/34/3. Reserved versus original has7 known wins/0 losses; versus no-trace6 wins/7 losses. Full-cohort effect bounds are[+12.50,+20.83]pp and[-4.17,+4.17]pp respectively, not confidence intervals. Answer delivery improved over original reasoning; advantage over direct answers is unestablished. [Scores, paired matrices, unknowns and costs](docs/answer-budget-results.md).

**October16 cost audit:** all48 native no-trace outputs finish within819tokens. Reserved consumes7.447..7.495x as many output tokens including interrupted-call bounds. This saved-only diagnostic adds no new accuracy result; it motivates a separate prefix/filler/empty content control instead of a cap/seed rerun. [Audit and limitations](docs/answer-budget-cost-audit.md). Protected final100 and reserve78 remain untouched.

Current priorities: external replication with budget-matched sampling controls (P0), paired reasoning-trace interventions (P1), and development-only entropy diagnostics (P2). This is the research agenda, not an established causal-faithfulness or novelty claim. See [direction v3](docs/research-direction-v3.md). Reserve78 is protected for one final confirmation only after external replication and a prospective precision assessment.

This follows [Agreement is not confidence](https://github.com/WesleyJunweiSu/WesleyJunweiSu.github.io/blob/main/app/page.tsx). It is a replication and extension of established test-guided selection work, not a claim of a new state of the art.

## First results

Qwen3-4B BF16, non-thinking; MBPP+ v0.2.0; **20 development tasks × 4 candidates**. All selectors share a frozen candidate pool. Hidden tests are read only after selection decisions have been written.

| Method | Correct returned / all tasks | Coverage |
|---|---:|---:|
| First candidate | 10/20 | 100% |
| Public-example selection | 11/20 | 100% |
| Generated-test selection | 10/20 | 100% |
| Syntactically filtered tests | 10/20 | 100% |
| Fixed abstention heuristic | 0/20 | 0% |
| Candidate oracle, diagnostic only | 12/20 | — |

The first 120 parsed generated assertions included **25 reference rejections**. Five tasks produced comparisons without `assert`; an AST normalization ablation recovered 40 assertions, but generated-test selection remained at 10/20. Reference rejection requires specification review; it is not a universal proof of an invalid test. Thirteen tasks had four text-identical candidates. These are exploratory results, not evidence of general superiority or statistical equivalence.

The historical audit found **7/134 different labels** between the old Windows evaluator and Linux EvalPlus primitives. Historical test accuracy changed from 75/100 to 82/100 for exactly the same code; this is **not a model improvement**.

![Pilot results](reports/figures/pilot-results.png)

## Read and reproduce

- [Use this research project from Mac or iPhone through the Windows host](docs/remote-access.zh.md)
- [Project instructions for Codex on any device](AGENTS.md)
- [Technical report v0.8: completed confirmation and routing ablation](reports/technical-report-v0.8.md)
- [Technical report v0.7: transferred gain and final confirmation freeze](reports/technical-report-v0.7.md)
- [Final 180-task confirmation protocol](configs/confirmation-protocol.json)
- [Technical report v0.6: 40 additional tasks and public-trigger coverage](reports/technical-report-v0.6.md)
- [Technical report v0.5: public-failure routing, repair and reasoning controls](reports/technical-report-v0.5.md)
- [When the 180-task confirmation split can be used](docs/confirmation-readiness.md)
- [Technical report v0.4: temperature intervention and selection instability](reports/technical-report-v0.4.md)
- [Technical report v0.3: input-only consensus and adaptive composition](reports/technical-report-v0.3.md)
- [Technical report v0.2: evaluator mechanisms and test semantics](reports/technical-report-v0.2.md)
- [Initial pilot report v0.1](reports/technical-report-v0.1.md)
- [Experiment log](reports/experiment-log.md)
- [Checkpoint and next experiment](PROGRESS.md)
- [Research protocol](docs/pilot-protocol.md) and [frozen splits](configs/split-manifest.json)
- [Related work](docs/related-work.md) and [claim ledger](docs/claim-ledger.md)
- [中文面试讲解与简历表述](docs/interview-notes.zh.md)
- [Environment and source provenance](docs/provenance.md)

Analysis needs Python 3.12; plots additionally require Matplotlib. From the repository root:

```bash
python -m unittest discover -s tests -v
python scripts/analyze_results.py historical-holdout
python scripts/analyze_results.py mbpp-pilot-20260905
python scripts/analyze_results.py mbpp-parser-ablation-20260905
python scripts/analyze_legacy_diagnostics.py
python scripts/build_test_audit.py
python scripts/analyze_consensus.py
python scripts/analyze_composition.py
python scripts/selector_cli.py --task Mbpp/564 --method public_tests
python scripts/selector_cli.py --task Mbpp/564 --method filtered_abstain
```

The CLI displays saved decisions and code; it does not execute generated code. Linux execution uses the `Isolated Linux evaluator` GitHub Actions workflow or its restricted Docker invocation. Never execute generated candidates directly on a normal host.

The latest diagnostic reproduces queue-order false timeouts in two cases and an integer logging failure in one; two historical timeouts remain unresolved. The 34 reference-rejecting tests are provisionally annotated as 22 wrong expectations, 11 specification ambiguities/conflicts and one hidden-domain mismatch. These are AI-assisted analyst judgments, not independent human labels. Historical entropy metrics have been [recomputed without retuning](runs/historical-holdout/policy-reanalysis.json); a private blog correction draft is included.

**New development result:** input-only execution consensus returns 11/20, and unique-code voting returns 10/20. A public-first composition proposed after inspecting those outcomes returns 12/20, matching this pool's oracle. The adaptive 12/20 result is not independent confirmation. Its saved-evidence demo is `python scripts/selector_cli.py --run mbpp-public-consensus-20260906 --task Mbpp/607 --method public_then_consensus`.

**September 7 follow-up:** raising only temperature to 1.0 produces 32 distinct source programs versus 30, but the oracle remains 12/20. Fixed execution consensus falls to 10/20 and public-first consensus to 11/20. The initial composition gain is therefore not stable across these two generation conditions. See report v0.4 and `python scripts/compare_temperature.py` for the paired evidence.

To resume local generation using the existing environment:

```powershell
& 'C:/Users/Asuka/Documents/techblog/.venv/Scripts/python.exe' -u scripts/generate_batch.py --model-path 'C:/Users/Asuka/Documents/techblog/models/Qwen3-4B'
```

Recorded candidate keys are skipped. This resumes the pilot; it does not silently expand to confirmation data. Full model/tokenizer checksums are in `configs/model-fingerprint.json`. Weight files and hidden benchmark data are excluded from Git.

## Scope and limitations

This is a runnable research harness and evidence-inspection CLI, not a production coding assistant. The pilot has no demonstrated benefit from generated-test filtering or abstention. The180-task confirmation and primary100-task development budget control are complete. Full S* reproduction, independent seed repetitions, external replication and paired causal interventions remain unfinished. The former calibration cohort is now development under split v2. The temperature intervention used the same seeds on the same exposed tasks; it is not independent task confirmation.

Local hardware: RTX 5070 Ti Laptop, 12,227 MiB. The two model-generation phases took 352.5 seconds combined, excluding loading and other overhead; peak allocated VRAM was 8.08 GiB. The parser ablation reused all generations and added zero model tokens. No GPU rental or paid model API was used; Linux jobs use the account's GitHub Actions allowance.

## Completion audit and amended development scope

See [v0.9](reports/technical-report-v0.9.md): completed reasoning11 rescues/15 attempts, incomplete0/26. This is a post-hoc association, not a causal effect. Actual reasoning cost remains72,297 tokens (31.22x control);73.65% occurred in incomplete attempts. The completed-only8.22x ratio is not pipeline cost.

[Split v2](configs/split-manifest-v2.json) reassigns former calibration60 to development:120 total, primary100 plus legacy pilot20. Original confirmation180 and reserve78 are unchanged. [Current research design](docs/research-direction-v3.md) prioritizes external replication and paired reasoning-content interventions. The development budget control is complete; external replication and paired trace interventions remain pending.

## Latest development budget control

For autonomous continuation, read [program.md](program.md) and its [research-automation reference mapping](docs/autoresearch-methods.md). These instructions adapt bounded experiment loops and evidence review to this project's protected evaluation protocol.

The [completed output-budget comparison](docs/matched-budget-development-results.md) gives reasoning77/100 versus baseline and independent nonthinking sampling72/100, with5 rescues and0 regressions on14 triggered tasks. Nonthinking used879 calls and28672 output tokens; reasoning14 calls and18241 output tokens. Identical output ceilings do not equal realized compute. This is adaptive development evidence, not independent confirmation or a causal-faithfulness result.

The [October1 temperature-only follow-up](docs/temperature-budget-results.md) leaves nonthinking at72/100:0 wins/0 losses, despite task/code variants increasing48→53. None of14 new candidate pools contains a correct answer. This limits the case for temperature-only tuning in this setting; it does not establish equivalence or general failure of independent sampling. The reasoning outputs were reused.
