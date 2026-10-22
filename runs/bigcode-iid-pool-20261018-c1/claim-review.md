# Claim review: bigcode-iid-pool-20261018-c1

Evidence review per [evidence-review](../../skills/evidence-review/SKILL.md), 2026-10-22. Reviewed artifacts (SHA256):

| Artifact | SHA256 |
| --- | --- |
| plan.json | 7217af3ca570a08b3570320abde476c3966b27a5763099a0662c4359dc70c7b7 |
| selected-decisions.json | 2ced47ecf6ce61df5eb85ae847b9932564cbad79950846432342ff7739c663ee |
| pool-manifest.json | e7462ad1f23645e6cdbc25c5ad71e1673c60439a04e0ec8fa59d4ad7c41e5ebe |
| generation-summary.json | 533c60abe92e2c1923e62114630eb925ef2e8b7d311760fff47cd82bf2c091ad |
| development-analysis.json | 9286ca9c00c97c5ffc69f4c122ae28d930e4aa133e07ff00443bec36c43bbf2b |
| development-task-matrix.json | d01a9684ce0ed088cf36b2536ec33a49281bb1b0bdf510d9117a143fb7dcff88 |
| result-audit.json | c36d460de83bca595346064512a561b1b73f23090e1668ff864194a235fa7f65 |
| scoring-cost.json | e145dfa835ced0719ee444aa41161114884ca56a0141bccb2dcf7b7b1d3f7d42 |
| docs/iid-pool-results.md | 0808391fa507ba95a1ce5eb6bfbf7857f9e43f31273924f1d7918f4829687815 |

Seal cb18ed2 (owner). Scoring: iid-pool-score.yml run 39197286956, the only dispatch. Import and analysis: import-iid-pool-scoring.yml run 39727660728 (audit_passed true). A separate local re-audit of all 8 batches (`audit_batch`) plus `aggregate` reproduced `development-analysis.json` exactly. No candidate code, test or reference was executed on a host.

## C1. At an equal 4096 output-token ceiling, the pool with a non-executing selector beats one reasoning trace on dev48

- Contrast: original minus S2 (primary). Denominator 48, 47 known pairs.
- Saved = recomputed: 2 known wins, 10 known losses; full48 bounds [-18.75, -14.58] pp; bootstrap lower endpoint [-33.33, -4.17], upper endpoint [-29.17, 0.00] (seed 20261018, 10,000 draws, descriptive only).
- Support: S1 identical; S3 2/9, [-16.67, -12.50].
- Counterevidence and alternatives: the reasoning anchor is cap-starved at 4096: it averaged 3,681 of 4,096 output tokens, and only 9 of 48 October15 reserved prefixes closed naturally within 3,072 tokens (per-trace cap status for `original` was not re-derived here). The October15 `reserved` arm (3072 thinking + 1024 answer, 11/34/3) is close to S2 (exploratory discordance 6 reserved-only successes, 7 S2-only successes). So the gap measures how a fixed 4096 ceiling is spent, not whether reasoning text carries information.
- Cost: pool 196,608 output tokens (48 x 4096); original 176,694. Equal ceiling, not equal compute. Anchors are cached October15 outcomes from a different date.
- Verdict: **SUPPORTED_WITH_SCOPE**. Permitted wording: "On BigCodeBench-Hard development48 with Qwen3-4B, spending a 4096 output-token ceiling on independent nonthinking samples with a non-executing selector solved 12 tasks versus 4 for one thinking trace truncated at the same ceiling (adaptive development evidence)." Not permitted: "independent sampling beats reasoning", or any statement about reasoning content.
- Required next evidence: a fresh frozen set, or a reasoning arm that is not cap-starved at matched compute.

## C2. Non-executing selection recovers no more than one sample

- Contrast: no_trace minus S2. 2 wins, 2 losses; bounds [-2.08, 2.08] pp. S1 = S2 = no_trace = 12/48.
- Verdict: **SUPPORTED_WITH_SCOPE** as "no detectable difference on 47 pairs". Not an equivalence claim; 4 discordant pairs is too few.

## C3. The pool contains more solutions than any selector picks

- Pool oracle 18/29/1 versus S2 12/35/1. Oracle is a coverage diagnostic that reads hidden outcomes; it is not an achievable accuracy.
- Verdict: **SUPPORTED_WITH_SCOPE** as a ceiling for selectors on this pool (at most 6 more tasks).

## Decision under the card's frozen rules

The second rule applies most precisely: S2 ≈ S1 ≈ no_trace while oracle coverage is higher. Next: an execution-evidence selector on this fixed pool (P1), no new generation. The first rule (pool clearly above reasoning) also holds, so external replication remains required before any paper claim.

## Unknowns and limits

BigCodeBench/657 is unknown in every arm (invalid reference). 4 of 393 unique pool candidates did not run before batch ceilings; they affect only the oracle. Call 64 of the interrupted parent was cut at 354 tokens by host sleep and is kept as recorded. Protected sets (MBPP reserve78, BigCodeBench final100, confirmation180) were not touched.
