#!/usr/bin/env python3
"""Host GPU throughput benchmark for Qwen3-4B decoding. Synthetic prompts only, no task data.

Why. Two measured costs bound every long run on the RTX 5070 Ti:
  - Short decodes run at about 20 tokens/s at batch 1 (c1 pool: 406 calls, 16.7 to 22.7 tok/s), while a 4B
    BF16 model on this card's memory bandwidth could decode several times faster. If the gap is per-step
    overhead, sampling several pool samples per step (n copies of one prompt in a batch) recovers it.
  - Long decodes fall off a cliff. October15 thinking calls reached 3,072 tokens at 18 to 21 tok/s, but all 13
    calls that ran past 3,400 tokens ended between 3,473 and 3,710 (11 of them at the 300 s wall), so after
    3,072 they decoded at about 3 to 4 tok/s, with allocated memory only 8.27 GiB. The dynamic KV cache of
    transformers 5.13 grows by torch.cat on every layer at every step; reserved but unallocated memory pushing
    the process past what the card had free, and Windows paging the rest to shared system RAM, is the
    likeliest cause. A preallocated (static) KV cache would remove the growth. The 8192
    comparison's thinking arm lives past that point, and its probe requires every 512-token segment of an
    8,192-token decode at 6 tok/s or more, which the October15 backend would fail.

What runs, once, on the host (about 25 minutes, at most about an hour):
  1. forward_step     64 bare single-token forwards (model time per step, without generate's overhead)
  2. 1,024-token sampling on one prompt: baseline (the settings every run used), each SDPA kernel forced
     (flash, memory-efficient, math), a static KV cache (torch.compile off, so only the cache differs).
     Each stops at 900 s.
  3. batched sampling of n copies of one prompt, n = 2, 4, 8 (stops growing once a peak passes the guard)
  4. greedy agreement with the baseline for each variant (first diverging token, numerics only)
  5. depth: a forced 8,192-token thinking decode after a 1,400-token synthetic prompt (the longest development
     input is 1,369 tokens), baseline and static cache, under the probe's own limits: 1,500 s wall, rate per
     512 tokens, and a stop as soon as one 512-token segment falls below 6 tok/s (the probe would fail there)
Each test records tokens/s, per-segment rate and reserved memory, peak allocated and reserved bytes,
GPU clocks, power and temperature, and on Windows this process's dedicated and shared GPU memory (shared
use is the spill). A failing variant is recorded as data and never retried. Outputs are discarded.

Decision rules, fixed before any number exists (applied by the project, not by this script):
  - Static cache for the 8192 arms if static_cache_8192 meets the probe's readiness rule (all 8,192 tokens
    within 1,500 s, peak allocation at or under the 11.5 GiB guard, every 512-token segment at 6 tok/s or
    more) and baseline_8192 does not. If both meet it, nothing changes; if neither does, the 8192 card is not
    feasible on this host as written and goes back to design before any approval.
  - Batched pool sampling at the n maximising speedup x c1 padding efficiency (0.911, 0.795, 0.685 for
    n = 2, 4, 8, from c1 sample lengths grouped in call order), only if that product is at least 1.5 and the
    peak projected to the real pool shape (n x (1,369 input + 4,096 output) tokens of KV cache) is at or under
    both the guard and the free memory measured before the run minus 1 GiB. Batching draws n samples under one
    seed, so the frozen per-call seeds cannot be reproduced; each recorded sample keeps its per-call
    distribution (the pool records samples in order and truncates the one that crosses the budget).
  - Forced kernels are diagnostic only here; adopting one would need its own depth test.
Any adopted change lands before the campaign approval, as a dated amendment of the 8192 card.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from verifier_study.journal import read, save, utc  # noqa: E402

CONFIG = 'configs/cap8192-development.json'
OUT = 'runs/gpu-benchmark-20261022'
TOKENS, DEPTH, GREEDY, SEGMENT, FORWARD_STEPS = 1024, 8192, 256, 512, 64
TEST_WALL_SECONDS, SEED = 900, 20261022
POOL_INPUT_TOKENS = 1369  # the longest development input
BATCHES = (2, 4, 8)
KERNELS = ('FLASH_ATTENTION', 'EFFICIENT_ATTENTION', 'MATH')
PROMPTS = {
    'nonthinking': 'Write a Python function that reads a CSV file of sales records with columns date, region and '
                   'amount, and returns the total amount per region per month as a nested dictionary. Include '
                   'error handling for malformed rows and a short docstring.',
    'thinking': 'A warehouse has shelves numbered 1 to 500. Every day a robot visits each shelf whose number is '
                'divisible by the day number and toggles a light on it. After 500 days, which lights are on? '
                'Explain your reasoning step by step, then give a Python function that computes the answer.',
}
# As long as the longest development input, without any task text: a synthetic module, then the question.
PROMPTS['long'] = ('Here is a helper module from the same warehouse codebase.\n\n' + ''.join(
    'def helper_%03d(values):\n    return [v * %d + %d for v in values if v %% %d]\n\n' % (i, i % 7 + 2, i, i % 5 + 2)
    for i in range(56)) + PROMPTS['thinking'])


def nvidia_state():
    """Clocks, power, temperature and device memory from nvidia-smi; None when it cannot be read."""
    fields = 'clocks.sm,clocks.mem,power.draw,temperature.gpu,pstate,memory.used,memory.free'
    try:
        out = subprocess.check_output(['nvidia-smi', '--query-gpu=' + fields, '--format=csv,noheader,nounits'],
                                      text=True, timeout=30).splitlines()[0]
    except (OSError, IndexError, subprocess.SubprocessError):
        return None
    return dict(zip(fields.split(','), (v.strip() for v in out.split(','))))


def process_gpu_memory(pid=None):
    """Windows only: this process's dedicated and shared GPU memory in bytes, through WMI (class names are
    not localised, unlike performance counter paths). Shared use above zero means VRAM spilled to system RAM."""
    if platform.system() != 'Windows':
        return None
    command = ("Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory | "
               "Where-Object { $_.Name -like 'pid_%d_*' } | Measure-Object DedicatedUsage,SharedUsage -Sum | "
               "ForEach-Object { '{0} {1}' -f $_.Count,[int64]$_.Sum }" % (pid or os.getpid()))
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command', command], capture_output=True, text=True,
                             timeout=60).stdout.split()
        if len(out) != 4 or int(out[0]) == 0:
            return None  # no counter instance for this process: unknown, not "no spill"
        return {'dedicated_bytes': int(out[1]), 'shared_bytes': int(out[3])}
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def kernel_context(name):
    if name is None:
        return contextlib.nullcontext()
    from torch.nn.attention import SDPBackend, sdpa_kernel
    return sdpa_kernel([getattr(SDPBackend, name)])


class Runner:
    """Loads the fingerprinted checkpoint once (as the 8192 backend does); one generate() per test."""

    def __init__(self, cfg):
        import bigcode_budget as parent
        parent.fingerprints()
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        from transformers import StoppingCriteria
        from verifier_study.generation import LocalCausalLM
        self.cfg = cfg
        self.lm = LocalCausalLM(cfg['model_path'], cfg['model'])
        self.torch = self.lm.torch
        self.criteria = StoppingCriteria
        self.inputs = {}
        for kind, text in PROMPTS.items():
            rendered = self.lm.tokenizer.apply_chat_template([{'role': 'user', 'content': text}], tokenize=False,
                                                             add_generation_prompt=True,
                                                             enable_thinking=kind != 'nonthinking')
            self.inputs[kind] = self.lm.tokenizer(rendered, return_tensors='pt').input_ids.to('cuda')

    def environment(self):
        torch, config = self.torch, self.lm.model.config
        props = torch.cuda.get_device_properties(0)
        heads = config.num_key_value_heads
        head_dim = getattr(config, 'head_dim', None) or config.hidden_size // config.num_attention_heads
        return {'python': platform.python_version(), 'torch': torch.__version__, 'cuda': torch.version.cuda,
                'gpu': props.name, 'total_bytes': props.total_memory,
                'compute_capability': '%d.%d' % (props.major, props.minor),
                'attn_implementation': getattr(config, '_attn_implementation', None),
                'kv_bytes_per_token': 2 * config.num_hidden_layers * heads * head_dim * 2,
                'model_allocated_bytes': int(torch.cuda.memory_allocated()),
                'alloc_conf': os.environ.get('PYTORCH_CUDA_ALLOC_CONF'),
                'prompt_tokens': {kind: int(ids.shape[1]) for kind, ids in self.inputs.items()}}

    def forward_step_seconds(self, steps=FORWARD_STEPS):
        """Mean time of one bare single-token forward with a KV cache, after a short prefill."""
        torch, model = self.torch, self.lm.model
        with torch.inference_mode():
            out = model(input_ids=self.inputs['nonthinking'], use_cache=True)
            past, token = out.past_key_values, out.logits[:, -1:].argmax(-1)
            torch.cuda.synchronize()
            began = time.monotonic()
            for _ in range(steps):
                out = model(input_ids=token, past_key_values=past, use_cache=True)
                past, token = out.past_key_values, out.logits[:, -1:].argmax(-1)
            torch.cuda.synchronize()
        return (time.monotonic() - began) / steps

    def generate(self, kind='nonthinking', batch=1, tokens=TOKENS, sample=True, kernel=None, static=False,
                 wall=TEST_WALL_SECONDS, floor=None):
        torch = self.torch
        ids = self.inputs[kind]
        settings = dict(self.cfg['sampling'])
        if not sample:
            settings = {'do_sample': False, 'eos_token_id': settings['eos_token_id'],
                        'pad_token_id': settings['pad_token_id'], 'temperature': None, 'top_p': None, 'top_k': None}
        if static:  # 5.13 would otherwise torch.compile a static cache on CUDA, timing the compiler too
            settings.update(cache_implementation='static', disable_compile=True)
        segments, began, stopped = [], [0.0], [None]

        class Watch(self.criteria):
            """Per-segment time and memory, the wall, and the rate floor. Called once per step, as the run
            backend's deadline check is."""
            def __call__(self, current, scores, **kwargs):
                made = current.shape[1] - ids.shape[1]
                elapsed = time.monotonic() - began[0]
                if made % SEGMENT == 0:
                    last = segments[-1]['seconds'] if segments else 0.0
                    segments.append({'tokens': made, 'seconds': elapsed,
                                     'reserved_bytes': int(torch.cuda.memory_reserved())})
                    if floor and SEGMENT / max(elapsed - last, 1e-9) < floor:
                        stopped[0] = 'floor'
                if elapsed >= wall:
                    stopped[0] = 'wall'
                return stopped[0] is not None

        rows_in = ids.repeat(batch, 1)  # n copies of one prompt; greedy refuses num_return_sequences > 1
        torch.cuda.empty_cache()
        torch.manual_seed(SEED)
        torch.cuda.manual_seed_all(SEED)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        began[0] = time.monotonic()
        with torch.inference_mode(), kernel_context(kernel):
            out = self.lm.model.generate(input_ids=rows_in, attention_mask=torch.ones_like(rows_in),
                                         max_new_tokens=tokens, min_new_tokens=tokens,
                                         stopping_criteria=[Watch()], **settings)
        torch.cuda.synchronize()
        seconds = time.monotonic() - began[0]
        return {'rows': [row[ids.shape[1]:].tolist() for row in out], 'seconds': seconds, 'segments': segments,
                'stopped': stopped[0],
                'peak_bytes': int(torch.cuda.max_memory_allocated()),
                'peak_reserved_bytes': int(torch.cuda.max_memory_reserved()),
                'process_gpu_memory': process_gpu_memory(), 'gpu': nvidia_state()}


def first_divergence(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def segment_rates(segments):
    """Tokens/s within each segment, from the cumulative (tokens, seconds) marks."""
    rates, last = [], (0, 0.0)
    for mark in segments:
        if mark['tokens'] > last[0] and mark['seconds'] > last[1]:
            rates.append(round((mark['tokens'] - last[0]) / (mark['seconds'] - last[1]), 2))
            last = (mark['tokens'], mark['seconds'])
    return rates


def benchmark(runner, limits, log=print):
    """Every test once, in a fixed order. A failure is data: recorded, never retried, the rest still run."""
    guard_bytes = limits['guard_peak_vram_bytes']
    environment = runner.environment()
    kv = environment['kv_bytes_per_token']
    report = {'environment': environment, 'gpu_before': nvidia_state(), 'tests': {}, 'greedy': {}}
    tests = report['tests']

    def measure(name, **kw):
        try:
            result = runner.generate(**kw)
        except Exception as exc:  # unsupported kernel or cache, out of memory
            tests[name] = {'settings': kw, 'error': (type(exc).__name__ + ': ' + str(exc))[:400]}
            log('%-22s error %s' % (name, type(exc).__name__))
            return None
        made = sum(len(r) for r in result['rows'])
        rates = segment_rates(result['segments'])
        n, prompt = kw.get('batch', 1), environment['prompt_tokens'][kw.get('kind', 'nonthinking')]
        tests[name] = {'settings': kw, 'output_tokens': made, 'seconds': result['seconds'],
                       'tokens_per_second': made / max(result['seconds'], 1e-9),
                       'segment_tokens_per_second': rates,
                       'last_to_first_segment': rates[-1] / rates[0] if len(rates) > 1 and rates[0] else None,
                       'reserved_by_segment': [m['reserved_bytes'] for m in result['segments']],
                       'peak_bytes': result['peak_bytes'], 'peak_reserved_bytes': result['peak_reserved_bytes'],
                       'over_guard': result['peak_bytes'] > guard_bytes,
                       'stopped': result['stopped'],
                       'projected_peak_bytes_pool_shape': result['peak_bytes'] + n * kv * (
                           POOL_INPUT_TOKENS + limits['pool_call_output'] - prompt - kw.get('tokens', TOKENS)),
                       'process_gpu_memory': result['process_gpu_memory'], 'gpu': result['gpu']}
        log('%-22s %7.1f tok/s  peak %.2f GiB  reserved %.2f GiB' % (
            name, tests[name]['tokens_per_second'], result['peak_bytes'] / 2 ** 30,
            result['peak_reserved_bytes'] / 2 ** 30))
        return result

    try:
        report['forward_step_seconds'] = runner.forward_step_seconds()
    except Exception as exc:
        report['forward_step_seconds'] = {'error': (type(exc).__name__ + ': ' + str(exc))[:400]}
    measure('baseline')
    for kernel in KERNELS:
        measure('kernel_' + kernel.lower(), kernel=kernel)
    measure('static_cache', static=True)
    for n in BATCHES:
        result = measure('batch_%d' % n, batch=n)
        if result is None or result['peak_bytes'] > guard_bytes:
            break  # a larger batch only needs more memory
    try:
        reference = runner.generate(tokens=GREEDY, sample=False)['rows'][0]
        variants = {'kernel_' + k.lower(): {'kernel': k} for k in KERNELS}
        variants.update(static_cache={'static': True}, batch_4_last_row={'batch': 4})
        for name, kw in variants.items():
            try:
                rows = runner.generate(tokens=GREEDY, sample=False, **kw)['rows']
                report['greedy'][name] = {'first_divergence': first_divergence(reference, rows[-1]),
                                          'compared_tokens': GREEDY}
            except Exception as exc:
                report['greedy'][name] = {'error': type(exc).__name__}
    except Exception as exc:
        report['greedy'] = {'error': (type(exc).__name__ + ': ' + str(exc))[:400]}
    depth = dict(kind='long', tokens=DEPTH, wall=limits['soft_call_seconds'],
                 floor=limits['guard_min_tokens_per_second'])
    measure('baseline_%d' % DEPTH, **depth)
    if 'error' not in tests['static_cache']:
        measure('static_cache_%d' % DEPTH, static=True, **depth)
    for name in ('baseline_%d' % DEPTH, 'static_cache_%d' % DEPTH):
        entry = tests.get(name, {})
        if 'segment_tokens_per_second' in entry:
            entry['meets_probe_rule'] = (entry['output_tokens'] == DEPTH and not entry['over_guard']
                                         and min(entry['segment_tokens_per_second'], default=0)
                                         >= limits['guard_min_tokens_per_second'])
    base = tests['baseline'].get('tokens_per_second')
    for entry in tests.values():
        if base and 'tokens_per_second' in entry:
            entry['speedup_vs_baseline'] = entry['tokens_per_second'] / base
    report['gpu_after'] = nvidia_state()
    return report


def free_gpu_mib():
    out = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
                                  text=True)
    return int(out.splitlines()[0])


def run(root=ROOT, runner_factory=Runner, free_mib=free_gpu_mib, log=print):
    root = Path(root)
    cfg = read(root / CONFIG)
    path = root / OUT / 'benchmark.json'
    if path.exists():
        raise ValueError('benchmark_already_recorded: ' + OUT)
    locks = sorted(str(p.relative_to(root)) for p in (root / 'runs').glob('*-campaign/campaign.lock'))
    if locks:
        raise ValueError('campaign_running: ' + ', '.join(locks))
    free = free_mib()
    if free < cfg['limits']['gpu_minimum_free_mib']:
        raise ValueError('insufficient_free_vram: %d MiB free, guard %d MiB; close other GPU programs' % (
            free, cfg['limits']['gpu_minimum_free_mib']))
    began = utc()
    report = benchmark(runner_factory(cfg), cfg['limits'], log)
    report.update(started_utc=began, finished_utc=utc(), free_mib_before=free, outputs_kept=False,
                  guard_peak_vram_bytes=cfg['limits']['guard_peak_vram_bytes'])
    path.parent.mkdir(parents=True, exist_ok=True)
    save(path, report)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--publish', action='store_true', help='commit the report and push it to main')
    args = parser.parse_args()
    try:
        path = run()
    except ValueError as exc:
        raise SystemExit(str(exc))
    print('saved', path.relative_to(ROOT).as_posix())
    if args.publish:
        from campaign import Repo
        repo = Repo(ROOT)
        repo.commit([OUT + '/benchmark.json'], 'GPU throughput benchmark on the host (synthetic prompts)')
        print('push:', repo.push('main') or 'ok')  # fast-forward only; if main moved: git pull, then push
    print(json.dumps({name: round(t['tokens_per_second'], 1) if 'tokens_per_second' in t else t.get('error')
                      for name, t in read(path)['tests'].items()}, indent=1))


if __name__ == '__main__':
    main()
