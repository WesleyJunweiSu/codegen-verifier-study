# Next-experiment options after P0 and P1 (2026-10-22)

Planning note, not a frozen card. Inputs: [iid pool results](iid-pool-results.md), [evidence selector results](iid-evidence-results.md), [external source discovery](external-source-discovery.md), [research direction v3](research-direction-v3.md).

## Where the evidence stands

On BigCodeBench-Hard development48 with Qwen3-4B and a 4096 output-token ceiling, a pool of independent samples solved 12 tasks with any selector, against 4 for one thinking trace. Selecting by public-example execution added one net task (13), which is null under the frozen rule. The pool contains a passing program for 18 tasks. Two gaps block a paper claim:

1. **Cap starvation.** The thinking anchor averaged 3,681 of 4,096 output tokens, and the October15 `reserved` arm (3072 thinking + 1024 answer) solved 11. The 4-vs-12 gap may say "4096 is too small for thinking", not "sampling beats thinking".
2. **One model, one exposed cohort.** All contrasts are adaptive development evidence on the same 48 tasks.

## Options

| Option | What it answers | Host GPU (estimate) | New infrastructure | Blockers |
| --- | --- | --- | --- | --- |
| A. Same model, 8192 ceiling on dev48 | Does thinking catch up when it is not cap-starved, at matched output tokens? Directly tests gap 1 | Thinking arm up to 393k tokens at about 16 tok/s ≈ 7 h; pool extension +196k tokens at about 21 tok/s ≈ 2.6 h; about 10 h in three sessions under the 4 h cap | Config plus a memory probe; scorer and analysis reuse the c1 path | Allocator peak at 4096 was 9.18 GB; 8192 decoding adds about 1.2 GB of KV cache, close to the 11.94 GiB physical limit, so a short probe must come first |
| B. Second model, same dev48 and ceiling | Does the 4096 result hold for another checkpoint? Partial answer to gap 2 | A smaller same-family model (for example Qwen3-1.7B, about 3.4 GB BF16) at an assumed 35 tok/s: about 400k tokens ≈ 3 to 4 h | Model download on the host, config, fingerprint checks; scorer reused | Owner must approve the download; a same-family model is weak external evidence |
| C. Dated external benchmark (LiveCodeBench Pro) | True external replication, gap 2 | Unknown until enrollment | Gated dataset, C++ default, privileged upstream judge to replace with a restricted scorer | Owner Hugging Face login and acceptance of the provider's conditions, then evaluator work before any generation |
| D. Model-generated tests on the fixed c1 pool | Can a stronger selector reach the remaining 5 oracle tasks? | About 48 tasks × a few calls ≈ under 1 h | Test-generation config, a new probe mode | Ceiling is small (at most 6 tasks); does not touch gap 1 or 2 |

Rates come from the recorded c1 and October15 runs (pool 196,608 tokens in 9,444.8 model seconds; thinking 176,694 tokens in 10,810.2 s). Token counts are ceilings; real use is usually lower.

## Recommendation

Run **A** first. It is the only option that can overturn the P0 reading, it needs no new data or model, and its memory probe is a few minutes. If thinking at 8192 still trails the pool, **B** becomes the cheapest replication, and **C** remains the route to an external claim once the owner resolves dataset access. D is worth doing only if a selector paper becomes the goal.

Every option keeps final100, reserve78 and confirmation180 untouched, and a frozen card precedes any generation.
