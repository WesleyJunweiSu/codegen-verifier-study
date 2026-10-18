---
name: interruption-recovery
description: Dispose of an interrupted, crashed or stale Codegen Verifier generation run without restarting it: classify journals, propose a reviewed partial seal, and hand the saved evidence to the unchanged scorer. Use whenever a run shows running/waiting with no live process, an expired deadline, or an unmatched active call.
---

# Interruption recovery

Version 1 (2026-10-18). Inherits every boundary in [codegen-research](../codegen-research/SKILL.md). This skill produces a reviewable disposition; it never restarts a generator or helper, retries a lost key, removes a lock, synthesizes a normal `complete` / `time_budget_exhausted` seal, or resets an expired budget.

## 1. Classify before believing any status string

```
python -B scripts/run_state.py classify <run_id>            # read-only, prints evidence + observation
python -B scripts/run_state.py classify <run_id> --host-check   # on the host that ran it: PID liveness
```

`evidence` is deterministic (schedule split into complete / attempted_lost / never_started, recorded and lost cost, file hashes); `observation` is volatile (deadline expired, heartbeat age, liveness). A missing heartbeat or an unverifiable PID is `NOT_VERIFIED`, not proof of death; confirm on the Windows host or via its journals before acting.

Precedents: October15 ([recovery-01](../../runs/bigcode-answer-budget-20261015/recovery-01/recovery-review.json), continuation within the original deadline) and October17 (partial seal after the deadline expired).

## 2. Choose the disposition

| Situation | Disposition |
|---|---|
| Original absolute deadline not yet expired, worker gone | One-time reviewed continuation that skips only the lost call and keeps the original deadline (October15 pattern) |
| Deadline expired | Partial seal of saved calls; lost and never-started calls become `missing` decisions scored as unknown; any further generation is a **new run id** with its own card and budget |
| `failure.json` present | Same as above; the failure record is evidence, not a retry ticket |
| Seal present but scoring never dispatched | Completion helper is re-entrant: restart it; idempotency files prevent a second dispatch |

## 3. Propose, review, seal (October17 commands)

```
python -B scripts/trace_content_recovery.py propose          # writes recovery-01/interruption-seal.json + recovery-review.json (status proposed_pending_review)
python -B scripts/trace_content_recovery.py verify           # bindings unchanged, evidence recomputes identically
# user edits recovery-review.json: status=reviewed_interrupted_partial_seal, reviewer, user_authorization
python -B scripts/trace_content_recovery.py seal             # runtime owner, committed tree: selected-decisions, selection-audit, decision-freeze under recovery-01/
python -B scripts/trace_content_recovery.py replay           # optional, Windows host: pinned-tokenizer replay of saved output_ids
python -B scripts/trace_content_recovery.py audit --uncommitted   # before the commit
# git add runs/<run>/recovery-01 && git commit && git push origin HEAD:main
python -B scripts/trace_content_recovery.py audit                 # committed tree
```

`scripts/trace_content_score.py verify_generation` and the completion helper accept either the normal seal or this reviewed partial seal. Scoring ceilings are unchanged; missing controls are unknown through the unchanged `candidate_outcome`.

For a new run, build the generator on [BoundedSession](../../src/verifier_study/bounded_session.py) and launch it through `scripts/launch_bounded.py` so heartbeat, failure records and classification work without a bespoke recovery script.

## 4. Deliverable

A short note (new file beside the run, or the recovery-review itself) stating: observed state and how it was checked, counts of complete / lost / never-started calls, cost retained, what remains unknown, the exact command sequence for the runtime owner, and the queue status change. Statuses: `READY_FOR_USER_REVIEW`, `BLOCKED_RUNTIME_OWNER`, `NOT_VERIFIED`.
