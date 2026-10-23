#!/usr/bin/env python3
"""Host benchmark of the CUDA-graph decode path (src/verifier_study/fast_decode.py). Synthetic prompts only.

Run it only after the cap8192 campaign has finished. It refuses beside a campaign lock, below the card's
free-memory floor, and a second time. About 30 minutes.

Why. The 2026-10-22 benchmark measured a bare single-token forward at 40.5 ms, about all of generate()'s
37.9 ms per token at batch 1, and a static-cache 8,192-token thinking decode at 12.4 tok/s. Replaying one
captured decode step removes the per-kernel launch cost without torch.compile or Triton.

What runs, once, on the prompts and seed of the 2026-10-22 benchmark (outputs are discarded):
  1. greedy, 256 tokens: HF static cache, then the graph path. First diverging token.
  2. sampled, 1,024 tokens, one seed: HF static, then graph. tok/s and first diverging token.
  3. depth: sampled 8,192 tokens after the 1,400-token synthetic prompt, under the probe's limits (1,500 s
     wall; stop as soon as one 512-token segment falls below 6 tok/s): HF static, then graph. Rate per
     segment, peak and reserved memory, this process's dedicated and shared GPU memory, first diverging token.
A failing test (a capture error, say) is recorded as data and never retried; the rest still run.

Decision rules, fixed before any number exists (applied by the project, not by this script):
  - Identity. The replay launches the kernels eager decoding launches, on the same inputs, so the tokens
    should be identical. If all three pairs are identical, a later card may use graph_sample as a backend
    change with unchanged tokens. Any divergence makes it a numerics change, which needs its own card
    amendment recording the divergence, as Amendment 2 did for the static cache.
  - Speed. Worth adopting only if graph_8192 meets the probe rule (all 8,192 tokens within the wall, every
    segment at 6 tok/s or more, peak at or under the guard), runs at 1.5 x static_8192 or more, and its
    shared GPU memory is no higher than static_8192's (no new spill).
  - Never for a running or approved campaign: its sources are bound by the owner's approval.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from gpu_benchmark import (CONFIG, DEPTH, GREEDY, TOKENS, Runner, first_divergence, free_gpu_mib,  # noqa: E402
                           nvidia_state, segment_rates)
from verifier_study.journal import read, save, utc  # noqa: E402

OUT = 'runs/gpu-benchmark-graph'
PAIRS = (('greedy', 'greedy_static', 'greedy_graph', dict(tokens=GREEDY, sample=False)),
         ('sampled', 'static_%d' % TOKENS, 'graph_%d' % TOKENS, dict(tokens=TOKENS)),
         ('depth', 'static_%d' % DEPTH, 'graph_%d' % DEPTH, None))  # None: the probe's depth limits
SPEEDUP_BAR = 1.5


class GraphRunner(Runner):
    """The 2026-10-22 Runner; `graph_path()` routes its generate() calls through graph_sample."""

    @contextlib.contextmanager
    def graph_path(self):
        from verifier_study.fast_decode import graph_sample
        model = self.lm.model
        model.generate = functools.partial(type(model).generate, model, custom_generate=graph_sample)
        try:
            yield
        finally:
            del model.generate


def benchmark(runner, limits, log=print):
    """Each pair once, HF static first, then graph. A failure is data: recorded, never retried."""
    report = {'environment': runner.environment(), 'gpu_before': nvidia_state(), 'tests': {}, 'identity': {}}
    tests, rows = report['tests'], {}
    depth = dict(kind='long', tokens=DEPTH, wall=limits['soft_call_seconds'],
                 floor=limits['guard_min_tokens_per_second'])

    def measure(name, graph, **kw):
        try:
            with runner.graph_path() if graph else contextlib.nullcontext():
                result = runner.generate(static=True, **kw)
        except Exception as exc:  # capture failure, out of memory
            tests[name] = {'settings': kw, 'error': (type(exc).__name__ + ': ' + str(exc))[:400]}
            log('%-14s error %s' % (name, type(exc).__name__))
            return
        rows[name] = result['rows'][0]
        rates = segment_rates(result['segments'])
        tests[name] = {'settings': kw, 'output_tokens': len(rows[name]), 'seconds': result['seconds'],
                       'tokens_per_second': len(rows[name]) / max(result['seconds'], 1e-9),
                       'segment_tokens_per_second': rates, 'stopped': result['stopped'],
                       'peak_bytes': result['peak_bytes'], 'peak_reserved_bytes': result['peak_reserved_bytes'],
                       'over_guard': result['peak_bytes'] > limits['guard_peak_vram_bytes'],
                       'process_gpu_memory': result['process_gpu_memory'], 'gpu': result['gpu']}
        log('%-14s %7.1f tok/s  peak %.2f GiB' % (name, tests[name]['tokens_per_second'],
                                                   result['peak_bytes'] / 2 ** 30))

    for pair, static, fast, kw in PAIRS:
        measure(static, False, **(kw or depth))
        measure(fast, True, **(kw or depth))
        if static in rows and fast in rows:
            report['identity'][pair] = {'identical': rows[static] == rows[fast],
                                        'first_divergence': first_divergence(rows[static], rows[fast]),
                                        'compared_tokens': min(len(rows[static]), len(rows[fast]))}
            tests[fast]['speedup_vs_static'] = (tests[fast]['tokens_per_second']
                                                / max(tests[static]['tokens_per_second'], 1e-9))
    for name in ('static_%d' % DEPTH, 'graph_%d' % DEPTH):
        entry = tests.get(name, {})
        if 'segment_tokens_per_second' in entry:
            entry['meets_probe_rule'] = (entry['output_tokens'] == DEPTH and not entry['over_guard']
                                         and min(entry['segment_tokens_per_second'], default=0)
                                         >= limits['guard_min_tokens_per_second'])
    report['gpu_after'] = nvidia_state()
    return report


def run(root=ROOT, runner_factory=GraphRunner, free_mib=free_gpu_mib, log=print):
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
                  guard_peak_vram_bytes=cfg['limits']['guard_peak_vram_bytes'], speedup_bar=SPEEDUP_BAR)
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
        repo.commit([OUT + '/benchmark.json'], 'CUDA-graph decode benchmark on the host (synthetic prompts)')
        print('push:', repo.push('main') or 'ok')  # fast-forward only; if main moved: git pull, then push
    report = read(path)
    print(json.dumps({'tokens_per_second': {name: round(t['tokens_per_second'], 1) if 'tokens_per_second' in t
                                            else t.get('error') for name, t in report['tests'].items()},
                      'identity': report['identity']}, indent=1))


if __name__ == '__main__':
    main()
