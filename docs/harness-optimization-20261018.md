# Harness and skills optimization, 2026-10-18

Why: the October17 interruption exposed that the generation harness had no protocol-level exit for an interrupted run (`audit_seal` accepts only `complete` / `time_budget_exhausted`), a host reboot wrote no failure record, the completion helper could never be restarted, and every run re-implemented its own session/watchdog/seal code. Full diagnosis: project-files report "接手审查与优化建议-20261018".

Everything below is new files or unbound scripts. No hash-bound source, config, journal or experiment card was edited; `runs/bigcode-trace-content-20261017/` original files are byte-identical (verified against `docs/agent-handoff/status-20261017.json`).

## A. Current interruption

| Piece | Path | What it does |
|---|---|---|
| Classifier | `scripts/run_state.py classify <run_id>` | Pure JSON: splits the frozen schedule into complete / attempted-lost / never-started, sums recorded and lost cost, hashes every original file. `--write` adds `recovery-01/interruption-seal.json`; `summary` prints `state/current.json` plus live classification. |
| Reviewed partial seal | `scripts/trace_content_recovery.py propose / verify / seal / replay / audit` | `propose` writes the interruption seal and a review template (`proposed_pending_review`). `seal` refuses until the user sets `reviewed_interrupted_partial_seal` with reviewer and authorization; it then writes `selected-decisions.json` (144 decisions, 45 `missing`), `selection-audit.json` and `decision-freeze.json` with status `interrupted_partial` under `recovery-01/`. CPU only. |
| Scorer entry | `scripts/trace_content_score.py verify_generation` | Accepts the normal seal or the reviewed partial seal; result carries `seal`, `session`, `mode`. `prepare_trace_content_scores.py`, `analyze_trace_content.py` and `finish_trace_content.py` consume it; missing controls are scored `unknown` by the unchanged `candidate_outcome`. The report gains an "Interrupted generation" paragraph. |

October17 numbers recomputed by the classifier: 51 complete (filler 25 / 10,006 tokens / 6,193 s; empty 26 / 12,037 tokens / 524 s), 1 lost (`BigCodeBench/963` filler, input 3,338, output unknown 0–1024), 44 never started. These match the 2026-10-17 snapshot exactly.

## B. Harness generalization

| Piece | Path |
|---|---|
| Journal primitives | `src/verifier_study/journal.py` (`sha`, `digest`, atomic `save`, fsync `append`, `check_bindings`, `file_bindings`, `pid_alive`) |
| Session kernel | `src/verifier_study/bounded_session.py`: `BoundedSession` owns lock, session-active, active-call, heartbeat (15 s), progress, failure, sessions, decision-freeze; a generator supplies `call(deadline)`; no retries; `observed_state()` |
| Launcher | `scripts/launch_bounded.py --run-dir runs/<id> -- <command>`: records worker exit; writes `failure.json {WorkerExitedWithoutRecord}` when a crash left none |
| Re-entrant helper | `finish_trace_content.py`: `claim_handoff()` refuses only while the previous helper PID is alive; `score-inputs/`, `scoring-dispatch-intent.json` and `dispatch-started.json` make export/intent/dispatch idempotent, so a restart never dispatches twice (tested) |
| Tests | `scripts/run_tests.py` (or `pytest`; `pyproject.toml` + `conftest.py` set paths); `.github/workflows/unit-tests.yml` runs 192 CPU contracts on every push, separate concurrency group, no Docker |
| State | `state/current.json` validated by `check_research_setup.py`; printed by `run_state.py summary` |

Legacy generators (`scripts/trace_content.py`, `answer_budget.py`, `bigcode_budget.py`) are frozen and untouched; new runs use the kernel.

## C. Skills and documents

- Five SKILL.md files rewritten to version 2: shared boundaries live once in `codegen-research`; each skill keeps only its own inputs, procedure, output and statuses (sizes 2.6–4.5 KB, previously 4.6–7.3 KB with ~40 % repeated text).
- New `skills/interruption-recovery/SKILL.md` with the exact command sequence.
- `skills/registry.json` v2 adds `commands` (read-only scripts a skill may run) and `writes` (allowed output patterns); `check_research_setup.py` verifies the scripts exist and the state file is well-formed.
- `docs/autoresearch-landscape-20261018.md`: 13 sources pinned (105 files) with licenses, reproduction depth and transfer map; `configs/upstream-sources.json` + `scripts/pin_upstream.py` make re-pinning reproducible.
- Dated sections moved out of `AGENTS.md` and `program.md` into `docs/history/`; `START_HERE` and `HANDOFF` point at the state file and the recovery commands.

## What still needs the user or the runtime owner

1. Review and approve `runs/bigcode-trace-content-20261017/recovery-01/recovery-review.json`.
2. On the Windows host: confirm no worker/helper process; `python -B scripts/trace_content_recovery.py seal`; optional `replay`; commit; `python -B scripts/finish_trace_content.py --start` (now re-entrant) for one scoring dispatch under the re-frozen `configs/trace-content-scoring-release.json`.
3. Decide the daily heartbeat automation (pause, or declare it read-only).
4. If the research still wants the remaining 45 control calls: a new run id with its own card and budget, built on `BoundedSession`.
