# Filler control redesign after the October17 slowdown

2026-10-19. Design proposal only: no model call, no scoring, no protected data. It replaces nothing frozen; the October17 run, its seal and its results stay as recorded. Implementation and any GPU work wait until `bigcode-iid-pool-20261018-c1` is sealed, so the host has one GPU job at a time.

## What the saved records show

All numbers come from `runs/bigcode-trace-content-20261017/generations.jsonl` and `runs/bigcode-answer-budget-20261015/generations.jsonl`; no task code was executed.

| Calls | Prefix length | Median output tokens/s | Max allocator peak (GiB) | Peak above 11.94 GiB physical | Hit 300 s soft wall |
| --- | --- | ---: | ---: | ---: | ---: |
| Oct17 filler | under 2,500 (2 calls) | 15.7 | 9.01 | 0 | 0 |
| Oct17 filler | 2,900 or more (23 calls) | 1.5 | 12.86 | 5 | 11 |
| Oct17 empty | under 2,500 (26 calls) | 23.4 | 8.33 | 0 | 0 |
| Oct15 reserved answer (real trace) | 2,900 or more (14 calls) | 11.3 | 12.34 | 4 | 0 |
| Oct15 reserved reasoning | under 800 prompt, 3,072 decoded (16 calls) | 18.8 | 8.23 | 0 | 0 |

1. **The slowdown is a cliff with prefix length, not a property of filler text.** Filler calls run at about 16 tokens/s up to about 2,000 prefix tokens and at about 1.5 tokens/s from 2,995 tokens on. The same prefix lengths with real reasoning text on October15 ran at 11–13 tokens/s; 15 filler calls have exactly the input length of an October15 answer call. Transformer compute does not depend on token identity, so content cannot explain an eightfold gap at equal length.
2. **Prefill memory grows roughly quadratically with prefix length.** Allocator peak rises from 9.0 GiB at 1,929 tokens to 12.9 GiB at 4,039, about 1.6–2.2 MB per added token and rising. The KV cache adds only about 0.15 MB per token, and the pinned `transformers` 5.13.0 `generate` already computes logits for the last position only (`logits_to_keep=1`). The remaining growth matches a materialized attention matrix during the one-shot prefill (inferred; the attention backend actually used on the Windows host is not recorded).
3. **Nine calls had an allocator peak above the card's physical memory.** A peak above 11.94 GiB cannot fit in dedicated VRAM, so those calls ran partly from shared system memory (Windows sysmem fallback). Allocator peaks below that line can still spill when other programs hold VRAM, and the session only checked free memory once at launch, so the October17 threshold cannot be reconstructed exactly. Inferred mechanism: host VRAM pressure above about 10 GiB allocator use pushed long-prefix calls into shared memory on October17, more severely than on October15.
4. **The 300 s soft wall turned that slowdown into informative missingness.** Every truncated call is a long-prefix filler call, and truncation leaves the answer unknown. Unknowns therefore depend on prefix length and host state, not only on the task. This is why the filler arm has 24 unknowns and why its bounds are uninformative.

The current c1 iid pool is not exposed to this: its prompts are about 400 tokens and decoding adds only KV cache, as the October15 reasoning calls show (8.2 GiB peak at 3,072 decoded tokens).

## Proposed design

**Runtime, applied to every arm.**
- Chunked prefill: feed the prefix in fixed 512-token chunks through the model's KV cache, then decode as before. This caps the transient attention matrix at 512 × L instead of L × L. Expected peak under 9.5 GiB at 4,096 prefix tokens (to be measured, not assumed). Precision stays BF16 and the 9216 MiB guard is unchanged.
- Chunked and one-shot prefill are not bitwise identical in BF16, so every arm, including the saved-prefix replay and empty, is regenerated under the same backend. No arm reuses October15 or October17 answers. This also removes the cross-date runtime confound of the October17 design.
- Per-call memory telemetry: free and total device memory before the call, allocator peak, and a recorded flag when the peak exceeds 95% of physical memory. A flagged call is reported, never silently dropped.

**Budget without time-dependent censoring.** Each answer gets the same 1,024-token cap. The per-call wall limit becomes a safety net only: 900 s soft plus 15 s grace. A call that still hits it stays unknown and is reported per arm with its prefix length, so any residual time censoring is visible instead of absorbed into the outcome.

**Arms on the same 48 exposed development tasks, paired seeds.**
1. Saved-prefix replay: the October15 reasoning prefix, original delimiters (anchor).
2. Donor trace: the saved reasoning prefix of a different development task, assigned by a fixed derangement of task order and truncated or cycled to the exact token length. Natural model text with the same length and style, no task-specific content. Primary control.
3. Period filler: the October17 one-for-one period-token replacement, kept for comparability with the earlier result and with filler literature. Secondary, known out of distribution.
4. Empty: exact body deletion (second anchor).

Primary contrast: saved-prefix minus donor trace. Secondary: saved-prefix minus period filler and minus empty. The donor trace can contain code for another task that misleads the answer; that harm is part of what "task-relevant content" means here and is reported, not filtered.

**Ceilings.** 192 calls (4 arms × 48), at most 1,024 output tokens each, one 14,400 s bounded session through `launch_bounded.py` and `keep_awake.py`, zero automatic retries, 0 paid spend. At the observed short-prefix rate of about 16–23 tokens/s and about 450 output tokens per answer, expected generation is roughly 1.5 h. Scoring reuses the restricted Docker pattern: 8 batches of 6 tasks, reference first, at most 4 programs per task plus reference.

**Before freezing.** One host probe of about two minutes, after c1 is sealed and with the owner's approval: synthetic prefixes of 1,000, 2,000, 3,000 and 4,096 tokens, one-shot versus chunked prefill, recording allocator peak, free memory, the SDPA backends available and decode tokens/s. It uses no benchmark task and produces no outcome. The design is frozen only if chunked prefill keeps every probe below 10.5 GiB and the 4,096-token decode rate stays within 20% of the 1,000-token rate.

## Decision this informs

Whether trace content carries information beyond context length on this model and benchmark, with the known caveat that a donor trace removes relevance but keeps naturalness, and the period filler removes both. It does not test serial computation: replaying a prefix through prefill is not decoding it. Results stay adaptive development evidence on exposed tasks; final100, reserve78 and confirmation180 remain untouched.
