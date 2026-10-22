# Host GPU benchmark, 2026-10-22

One owner-run benchmark on the host, using synthetic prompts only. Raw record: [benchmark.json](../runs/gpu-benchmark-20261022/benchmark.json). Script and pre-registered rules: [gpu_benchmark.py](../scripts/gpu_benchmark.py).

- **When:** 22:45–23:24 UTC.
- **Hardware and software:** RTX 5070 Ti Laptop GPU (12.8 GB), torch 2.11.0+cu128, transformers 5.13.0, SDPA attention.
- **Memory:** 10,965 MiB was free before the model loaded. The model allocates 8.04 GB.

## Results

| Test | tok/s | vs baseline | Peak allocated | Peak reserved | Shared (spill) |
|---|---|---|---|---|---|
| Baseline, 1,024 tokens | 26.4 | 1.00 | 7.71 GiB | 7.82 GiB | 86 MB |
| Forced flash / memory-efficient kernel | error: no available kernel | | | | |
| Forced math kernel | 24.7 | 0.94 | 7.71 GiB | 7.82 GiB | 86 MB |
| Static cache, 1,024 | 23.2 | 0.88 | 7.67 GiB | 7.70 GiB | 86 MB |
| Batch 2 (total tok/s) | 42.7 | 1.62 | 8.08 GiB | 8.62 GiB | 86 MB |
| Batch 4 | 75.5 | 2.86 | 8.49 GiB | 11.19 GiB | 218 MB |
| Batch 8 | 18.8 | 0.71 | 9.32 GiB | 21.48 GiB | 11.09 GB |
| Baseline, 8,192 after a 1,699-token prompt | 8.9 | 0.34 | 9.55 GiB | 11.89 GiB | 1.06 GB |
| Static cache, 8,192 after the same prompt | 12.4 | 0.47 | 9.13 GiB | 10.04 GiB | 86 MB |

Notes on the table:

- **The 86 MB shared row is the floor.** It is the same in every test without spill, so treat it as the baseline level rather than a spill.
- **Bare forward step:** 40.5 ms. That accounts for nearly all of the 37.9 ms per token that `generate` takes at batch 1. So the per-step cost sits in the model forward (kernel launches under Windows), not in generate's own Python.
- **Greedy agreement with the baseline over 256 tokens:**
  - math kernel: identical, so the default SDPA path on this build is the math kernel
  - static cache: first divergence at token 147
  - row 4 of batch 4: first divergence at token 147

  These are numerics only.

### Rate per 512 tokens at depth (tok/s)

- **Baseline (growing cache):** 20.1, 19.0, 17.5, 15.3, 14.2, 13.0, 12.3, 11.6, 11.3, 10.8, 10.2, 9.6, 9.3, 8.8, 8.2, **1.9**.
  - Reserved memory stays at 8.92 GiB through 4,096 tokens, then climbs to 11.89 GiB. The last segment spilled to system RAM.
  - This matches the October15 cliff: calls stuck at 3,473–3,710 tokens when the 300 s wall hit them.
- **Static cache:** 11.6 to 12.6 in every segment. Reserved memory is flat at 10.04 GiB, and the run finished in 663 s.

## Decisions, by the rules fixed before the run

1. **Static cache: adopted for thinking calls.** `static_cache_8192` meets the probe rule: all 8,192 tokens in 663 s, a 9.13 GiB peak against the 11.5 GiB guard, and every 512-token segment at 11.6 tok/s or more. `baseline_8192` does not (its last segment ran at 1.9 tok/s).
   - The rule said "the 8192 arms". It is applied to the thinking calls only, because only they run past the cliff.
   - Pool calls are capped at 4,096 new tokens, and the longest of the 503 sealed c1 pool samples was 819. With the growing cache, the baseline stayed at or above 11.6 tok/s with reserved memory flat at 8.92 GiB through 4,096 tokens.
   - Pool calls therefore keep c1's backend unchanged, so the 8192 pool stays homogeneous with its sealed 4096 prefix.
2. **Batched pool sampling: not adopted.**
   - Batch 2: speedup × padding efficiency = 1.62 × 0.911 = 1.47, below the 1.5 bar.
   - Batch 4: 2.86 × 0.795 = 2.27, but its peak projected to the pool shape is 10.90 GiB. That is above the free memory before the run minus 1 GiB (9.71 GiB), and it already spilled 218 MB at 1,024 tokens.
   - Batch 8 spilled 11 GB.
3. **Forced kernels: diagnostic only.** Flash and memory-efficient kernels are unavailable in this torch build, and math is the default path.

## Consequence for the free-memory floor

- **What the static thinking call needs:** 10,474 MiB of dedicated VRAM for the whole process (WMI), measured with a 1,699-token prompt. The real longest input, 1,369 tokens, needs about 46 MiB less.
- **Why 9,216 MiB is not enough:** at that floor the call would spill, and a spilled call is `resource_limited`, which scores unknown.
- **New floor for this card:** 10,752 MiB. That is raised, not lowered; the benchmark started with 10,965 MiB free.

## Not pursued now

- **CUDA graphs (torch.compile, reduce-overhead):** the most likely way to cut the 40 ms forward step. On Windows it needs Triton, and it would change the pinned runtime.
- **Building flash attention:** would also change the pinned runtime, and attention is not the batch-1 bottleneck at short context.
- **Batched sampling with a static cache:** not measured, so it was not adopted.
