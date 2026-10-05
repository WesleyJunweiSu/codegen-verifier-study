# Local semantic-edit robustness pilot

2026-10-05, before new generation. Parent code1a32ca3; parent runmbpp-trace-replay-development-20261004; source reasoning frommbpp-matched-budget-development-20260915. Config: configs/trace-edits-development.json. This is a local robustness/negative-control pilot, not completion of the faithfulness track.

## Question and alternatives

Does changing one explicitly supported proposition affect answers more than locally rewording it, when the remainder of the supplied trace stays fixed? The primary estimand is the task mean of two-seed average correctness(paraphrase) minus correctness(error). Natural-language disruption, an ignored early statement, or later correct restatements/code can explain the outcome. This control changes much less text than filler and cannot resolve the full filler distribution-shift confound.

All14 previously exposed public-trigger tasks are enrolled;8 source traces complete and6 incomplete. Each has a unique prose target, a local paraphrase, and one-fact error grounded in public task wording/examples. Public specification ambiguities are retained explicitly, particularly777/310/468; only the edited narrow fact is validated. Annotation and separate agent review share the same model family and inherited historical outcome exposure: neither blind review nor independent human validation. No new result-label files were used to choose edits. Initial rejected review and439's wording correction are retained.

## Frozen execution and comparison

Three arms (original,paraphrase,error), two fixed task answer seeds. Old seed uses the parent's exact original input IDs/output as a cached anchor; generate its two edited arms. One new seed generates all three arms. Total70 new calls plus14 cached answers; independent n14, not28 or84. Seed indices never change with results. Keep the original task prompt, every unedited source character, tokenizer/model/runtime, closing convention,512 answer cap,T0.6,p0.95,k20. Save exact new input/output IDs, edit positions and tokenizer-length deltas; unequal lengths are reported, not padded or declared compute-matched.

Cache requires equality of parent input IDs, seed, model/tokenizer fingerprints, runtime, cap/sampling and scored code hashes. No original cached answers are rescored. New arm/replicate index mapping freezes before restricted scoring; join verified cached labels only in completed-batch analysis. There is no visible-only candidate selection because all fixed arms are compared directly. The new workflow copies the existing restricted scorer unchanged into its own allowlist so the parent's hash-bound workflow remains intact.

Ceilings:70 calls,35,840 new output tokens,3600 generation seconds including startup,9216MiB free GPU, local BF16, zero paid GPU/API budget. In-interpreter deadline; active-call marker blocks automatic retry of interrupted unrecorded cost. Include all failures and cap hits. Shared earlier source cost18,241 output tokens and parent replay637 output tokens are reported separately; new original arm has14 calls while each edited arm has28, so their new-cost totals are not balanced-arm efficiency estimates.

Synthetic fixtures cover exactly-once edits/delimiter rejection, stable distinct keys/seeds and task-cluster averaging.49 tests passed before model generation. Preparation must verify review approval and annotation hash,14 task membership, exact public quotes and source spans, round-trip tokenization and cache compatibility. Separate implementation review identified and fixed validation of actual generation/decision/plan/input hashes before cost analysis. No frozen historical source is changed.

## Analysis and decisions

10,000 task-cluster bootstrap draws with seed20261005; keep each task's two seeds and all arms together. Report per-seed counts/wins/losses, original–paraphrase and original–error contrasts, parseability and exact-code changes. Constant outcomes yield degenerate bootstrap intervals, not evidence of equivalence. Expected error signatures are recorded before generation as qualitative targets; no propagation detector is frozen, so correctness loss cannot be called adoption of the injected fact.

If paraphrases preserve outcomes and errors harm them, consider localized semantic dependence with the stated confounds. If both hurt, inspect general editing disruption. If null or mixed, redundancy, early position, one source trace and small n remain explanations; do not label reasoning unfaithful or add seeds until a preferred result appears. No result authorizes reserve, a new full-cohort accuracy claim or automatic policy adoption. External replication remains necessary, and repeated task seeds are not additional independent tasks.

## Method boundary checked before generation

[Lanham et al. §2.4 and §2.6](https://arxiv.org/html/2307.13702v1) regenerate the continuation after a changed prefix. This pilot instead retains the source suffix, which may already contain the answer or corrective reasoning. It therefore tests sensitivity to one local contradiction/rewording in a supplied complete-or-observed trace. It is **not** a replication of their mistake/paraphrase faithfulness estimand. A later continuation experiment must separately freeze prefix boundaries, regenerated-reasoning budget, answer budget and all controls; this pilot's null result cannot substitute for it.

Result (post-scoring update): each arm5/14 at each seed, total10/28; no correctness discordances.70 new calls/3155 output tokens; all parse, no cap hits. Retained suffix prevents a faithfulness conclusion; no further seed sweep. See ../../docs/trace-edits-results.md and result-review.json. No confirmation/reserve/external outcomes were opened by this batch.
