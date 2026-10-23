"""Batch-1 sampling whose decode forward replays one CUDA graph. Offline speed path: no frozen run uses it.

Why. The 2026-10-22 host benchmark measured a bare single-token forward of Qwen3-4B at 40.5 ms (dynamic
cache, 58-token prompt), about all of the 37.9 ms per token that generate() takes at short context. Hundreds
of small kernel launches per step under Windows are the likeliest share of that. A CUDA graph records one
decode forward's kernels once and replays them with a single launch. torch.compile's reduce-overhead mode
does the same but needs Triton on Windows; torch.cuda.CUDAGraph needs nothing beyond the pinned torch.
What a graph cannot remove: with a static cache, HF passes a 4D mask, which turns off SDPA's GQA path, so
every layer expands K and V over the whole cache length every step. The same benchmark's static decode
took 43.1 ms per token on a 1,081-slot cache and 80.9 ms on a 9,890-slot one, so at least 38 ms of a deep
step grows with the cache and stays. The gain is therefore largest at short context.

What changes, and what does not. `graph_sample` is a `custom_generate` callable for transformers 5.13
`generate(..., cache_implementation='static', disable_compile=True)`. generate() still prepares the
generation config, the logits processors, the stopping criteria and the static cache; the prefill is HF's
`_prefill`; the per-token sampling below copies HF's `_sample` line for line, so the random stream is
consumed identically. Only the decode forward differs: the token, its position and the 4D mask
(`slot <= position`, exactly what HF builds for a static cache) live in fixed buffers, and on CUDA the
forward is captured once per call and replayed. Off CUDA the same buffered forward runs eagerly, which is
how the CPU tests check it token for token against HF.

The static cache writes at its own device counter (`StaticLayer.cumulative_length`), not at a passed
position. Capture needs warm-up forwards on a side stream first; each would advance that counter, so every
warm-up runs at the real first decode position with the real first token and is rewound afterwards. The
slot it wrote holds what the first replay writes again before anything reads it.

Limits: batch 1, unpadded input_ids (no inputs_embeds), static cache, sequences only (no scores or dict
output). These raise rather than fall back. generate() itself does not hand a callable custom_generate the
streamer or synced_gpus arguments: they are dropped silently, so do not pass them.
"""
from __future__ import annotations

import contextlib

import torch
from torch import nn

WARMUP = 3  # side-stream forwards before capture (cuBLAS handles and workspaces, allocator pools)


def static_layers(cache):
    from transformers.cache_utils import StaticLayer
    layers = getattr(cache, 'layers', None)
    if not layers or not all(isinstance(layer, StaticLayer) for layer in layers):
        raise ValueError('graph_sample_needs_static_cache: pass cache_implementation="static"')
    return layers


class DecodeStep:
    """One single-token forward over fixed buffers; captured into a CUDA graph when `graph` is true."""

    def __init__(self, model, cache, token, position, graph, warmup=WARMUP):
        device = token.device
        self.model, self.cache, self.layers = model, cache, static_layers(cache)
        length = self.layers[0].max_cache_len
        self.token = token.view(1, 1).clone()
        self.position = torch.full((1, 1), position, dtype=torch.long, device=device)
        self.slots = torch.arange(length, device=device).view(1, 1, 1, length)
        self.graph, self.logits = None, None
        if warmup:
            self.warm_up(warmup, side_stream=graph)
        if graph:
            self.graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(self.graph):
                self.logits = self.forward()

    def forward(self):
        mask = self.slots <= self.position
        return self.model(input_ids=self.token, position_ids=self.position, attention_mask=mask,
                          past_key_values=self.cache, use_cache=True, return_dict=True).logits

    def warm_up(self, count, side_stream):
        counters = [layer.cumulative_length.clone() for layer in self.layers]
        stream = torch.cuda.Stream() if side_stream else None
        if stream is not None:
            stream.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(stream) if stream is not None else contextlib.nullcontext():
            for _ in range(count):
                self.forward()
                for layer, counter in zip(self.layers, counters):
                    layer.cumulative_length.copy_(counter)
        if stream is not None:
            torch.cuda.current_stream().wait_stream(stream)

    def __call__(self, token, position):
        self.token.copy_(token.view(1, 1))
        self.position.fill_(position)
        if self.graph is None:
            return self.forward()
        self.graph.replay()
        return self.logits


def graph_sample(model, input_ids, logits_processor, stopping_criteria, generation_config, synced_gpus=False,
                 streamer=None, use_graph=None, warmup=WARMUP, **model_kwargs):
    """`generate(custom_generate=graph_sample, cache_implementation='static', disable_compile=True, ...)`.

    `use_graph` defaults to whether the input is on CUDA; `use_graph=False` with `warmup=0` is the plain
    buffered forward. Returns the sequences tensor, as `generate()` does without `return_dict_in_generate`.
    """
    cache = model_kwargs.get('past_key_values')
    static_layers(cache)
    if input_ids.shape[0] != 1:
        raise ValueError('graph_sample_needs_batch_1')
    if synced_gpus or streamer is not None or generation_config.return_dict_in_generate:
        raise ValueError('graph_sample_returns_sequences_only')
    mask = model_kwargs.get('attention_mask')
    if mask is not None and not bool(mask.all()):
        raise ValueError('graph_sample_needs_unpadded_input')
    if model_kwargs.get('inputs_embeds') is not None:
        raise ValueError('graph_sample_needs_input_ids')  # positions below come from input_ids
    if use_graph is None:
        use_graph = input_ids.device.type == 'cuda'
    pad_token_id = generation_config._pad_token_tensor
    if pad_token_id is not None:
        pad_token_id = pad_token_id.to(input_ids.device)
    has_eos_stopping_criteria = any(hasattr(criteria, 'eos_token_id') for criteria in stopping_criteria)
    unfinished_sequences = torch.ones(1, dtype=torch.long, device=input_ids.device)
    logits = model._prefill(input_ids, generation_config, model_kwargs, is_first_iteration=True).logits
    if int(static_layers(cache)[0].cumulative_length) != input_ids.shape[1]:
        raise ValueError('graph_sample_prefill_did_not_fill_the_prompt')  # the cache's slot is the position
    step = None
    with model._optimize_model_for_decode():
        while True:
            # From here to the stopping check: HF `_sample`, unchanged.
            next_token_logits = logits[:, -1, :].to(copy=True, dtype=torch.float32, device=input_ids.device)
            next_token_scores = logits_processor(input_ids, next_token_logits)
            if generation_config.do_sample:
                probs = nn.functional.softmax(next_token_scores, dim=-1)
                next_tokens = torch.multinomial(probs, num_samples=1).squeeze(1)
            else:
                next_tokens = torch.argmax(next_token_scores, dim=-1)
            if has_eos_stopping_criteria:
                next_tokens = next_tokens * unfinished_sequences + pad_token_id * (1 - unfinished_sequences)
            input_ids = torch.cat([input_ids, next_tokens[:, None]], dim=-1)
            unfinished_sequences = unfinished_sequences & ~stopping_criteria(input_ids, None)
            if unfinished_sequences.max() == 0:
                break
            position = input_ids.shape[1] - 1
            if step is None:
                step = DecodeStep(model, cache, next_tokens, position, use_graph, warmup)
            logits = step(next_tokens, position)
    del step
    return input_ids
