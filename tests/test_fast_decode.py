"""fast_decode.graph_sample against HF's own static-cache generate(), token for token, on a tiny random Qwen3.

Needs torch and transformers (the fast-decode workflow installs the pinned CPU builds); skipped otherwise.
A CUDA graph only exists on a GPU, so these tests check everything around it: the buffered forward, the
4D mask and positions, the cache counter rewind after warm-up, sampling, stopping, and the refusals. The
replay itself is checked on the host by scripts/gpu_benchmark_graph.py.
"""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
HAS_STACK = all(importlib.util.find_spec(name) for name in ('torch', 'transformers'))
SAMPLING = json.loads((ROOT / 'configs/cap8192-development.json').read_text())['sampling']
STATIC = {'cache_implementation': 'static', 'disable_compile': True}


@unittest.skipUnless(HAS_STACK, 'torch and transformers unavailable')
class GraphSampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch
        from transformers import Qwen3Config, Qwen3ForCausalLM
        from verifier_study.fast_decode import graph_sample
        cls.torch, cls.graph_sample = torch, staticmethod(graph_sample)
        torch.manual_seed(0)
        config = Qwen3Config(vocab_size=151936, hidden_size=64, intermediate_size=128, num_hidden_layers=2,
                             num_attention_heads=4, num_key_value_heads=2, head_dim=16,
                             max_position_embeddings=4096, attn_implementation='sdpa')
        cls.model = Qwen3ForCausalLM(config).to(torch.bfloat16).eval()
        cls.prompts = [torch.randint(0, 150000, (1, n)) for n in (1, 37, 300)]

    def generate(self, ids, seed, fast, tokens=48, settings=None, **extra):
        torch = self.torch
        settings = dict(SAMPLING if settings is None else settings, **STATIC, **extra)
        if fast:
            settings.update(custom_generate=self.graph_sample, use_graph=False)
        else:
            settings.pop('warmup', None)
        vars(self.model).pop('_cache', None)  # generate() would reuse a larger static cache from an earlier call
        torch.manual_seed(seed)
        with torch.inference_mode():
            out = self.model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=tokens,
                                      **settings)
        return out[0, ids.shape[1]:].tolist()

    def test_sampled_tokens_match_hf_with_and_without_warm_up(self):
        for ids in self.prompts:
            for seed in (1, 2, 3):
                reference = self.generate(ids, seed, fast=False)
                self.assertEqual(len(reference), 48)
                for warmup in (0, 3):
                    with self.subTest(prompt=ids.shape[1], seed=seed, warmup=warmup):
                        self.assertEqual(self.generate(ids, seed, fast=True, warmup=warmup), reference)

    def test_greedy_tokens_match_hf(self):
        greedy = {'do_sample': False, 'temperature': None, 'top_p': None, 'top_k': None,
                  'eos_token_id': SAMPLING['eos_token_id'], 'pad_token_id': SAMPLING['pad_token_id']}
        for ids in self.prompts:
            reference = self.generate(ids, 0, fast=False, tokens=64, settings=greedy)
            self.assertEqual(self.generate(ids, 0, fast=True, tokens=64, settings=greedy), reference)

    def test_an_end_token_stops_both_at_the_same_place(self):
        ids = self.prompts[1]
        end = self.generate(ids, 5, fast=False)[10]
        settings = dict(SAMPLING, eos_token_id=[end] + SAMPLING['eos_token_id'])
        reference = self.generate(ids, 5, fast=False, settings=settings)
        self.assertLessEqual(len(reference), 11)
        self.assertEqual(reference[-1], end)
        self.assertEqual(self.generate(ids, 5, fast=True, settings=settings, warmup=3), reference)

    def test_a_caller_stopping_criterion_and_the_last_cache_slot(self):
        from transformers import StoppingCriteria
        ids = self.prompts[1]

        class AtTwenty(StoppingCriteria):
            def __call__(self, current, scores, **kwargs):
                return current.shape[1] - ids.shape[1] >= 20

        reference = self.generate(ids, 7, fast=False, stopping_criteria=[AtTwenty()])
        fast = self.generate(ids, 7, fast=True, stopping_criteria=[AtTwenty()], warmup=3)
        self.assertEqual((len(fast), fast), (20, reference))
        for tokens in (1, 2):  # with 2, the one decode writes the last slot of a fresh 38-slot cache
            self.assertEqual(self.generate(ids, 7, fast=True, tokens=tokens, warmup=3),
                             self.generate(ids, 7, fast=False, tokens=tokens))

    def test_the_same_forwards_with_the_same_mask_and_positions_as_hf(self):
        torch, ids, calls = self.torch, self.prompts[1], []
        inner = self.model.model  # the decoder stack: HF leaves positions to it, the fast path passes them
        forward = inner.forward

        def recorded(*args, **kwargs):
            calls.append([None if kwargs.get(key) is None else kwargs[key].clone()
                          for key in ('input_ids', 'position_ids', 'attention_mask')])
            return forward(*args, **kwargs)

        inner.forward = recorded
        try:
            self.generate(ids, 9, fast=False, tokens=16)
            hf, calls[:] = list(calls), []
            self.generate(ids, 9, fast=True, tokens=16, warmup=0)
        finally:
            del inner.forward
        self.assertEqual([c[0].shape[1] for c in hf], [37] + [1] * 15)  # no forward after the last token
        self.assertEqual(len(calls), len(hf))
        self.assertTrue(all(value is not None for call in hf for value in call))
        for ours, theirs in zip(calls, hf):
            for a, b in zip(ours, theirs):
                self.assertEqual(a is None, b is None)
                if a is not None:
                    self.assertEqual((a.dtype, a.shape), (b.dtype, b.shape))
                    self.assertTrue(torch.equal(a, b))

    def test_refuses_what_it_does_not_reproduce(self):
        torch, ids = self.torch, self.prompts[1]
        fast = dict(custom_generate=self.graph_sample, max_new_tokens=4, **SAMPLING)
        with torch.inference_mode():
            with self.assertRaisesRegex(ValueError, 'graph_sample_needs_static_cache'):
                self.model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), **fast)
            pair = ids.repeat(2, 1)
            with self.assertRaisesRegex(ValueError, 'graph_sample_needs_batch_1'):
                self.model.generate(input_ids=pair, attention_mask=torch.ones_like(pair), **fast, **STATIC)
            padded = torch.ones_like(ids)
            padded[0, 0] = 0
            with self.assertRaisesRegex(ValueError, 'graph_sample_needs_unpadded_input'):
                self.model.generate(input_ids=ids, attention_mask=padded, **fast, **STATIC)
            with self.assertRaisesRegex(ValueError, 'graph_sample_returns_sequences_only'):
                self.model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), return_dict_in_generate=True,
                                    **fast, **STATIC)
            embeds = self.model.get_input_embeddings()(ids)
            with self.assertRaisesRegex(ValueError, 'graph_sample_needs_input_ids'):
                self.model.generate(inputs_embeds=embeds, attention_mask=torch.ones_like(ids), **fast, **STATIC)

    def test_the_benchmark_runner_routes_through_graph_sample_and_restores_generate(self):
        import types
        from unittest.mock import patch
        from transformers import StoppingCriteria
        import gpu_benchmark
        import gpu_benchmark_graph
        torch = self.torch
        runner = object.__new__(gpu_benchmark_graph.GraphRunner)
        runner.cfg = json.loads((ROOT / gpu_benchmark.CONFIG).read_text())
        runner.lm = types.SimpleNamespace(model=self.model, torch=torch, tokenizer=None)
        runner.torch, runner.criteria = torch, StoppingCriteria
        runner.inputs = {'nonthinking': self.prompts[1]}
        no_cuda = {name: (lambda *a, **k: 0) for name in ('synchronize', 'reset_peak_memory_stats', 'empty_cache',
                                                          'max_memory_allocated', 'max_memory_reserved',
                                                          'memory_reserved', 'manual_seed_all')}
        with patch.multiple(torch.cuda, **no_cuda), patch.object(gpu_benchmark, 'nvidia_state', lambda: None):
            vars(self.model).pop('_cache', None)
            plain = runner.generate(tokens=40, static=True)['rows'][0]
            with runner.graph_path():
                routed = runner.generate(tokens=40, static=True)['rows'][0]
            self.assertEqual(runner.graph_calls, ['cpu'])
            self.assertNotIn('generate', vars(self.model))
            runner.generate(tokens=8, static=True)
            self.assertEqual(runner.graph_calls, ['cpu'])  # outside graph_path nothing is routed
        self.assertEqual((len(routed), routed), (40, plain))


if __name__ == '__main__':
    unittest.main()
