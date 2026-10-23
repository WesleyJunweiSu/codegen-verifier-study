#!/usr/bin/env python3
"""Host benchmark of the CUDA-graph decode path (src/verifier_study/fast_decode.py). Synthetic prompts only.

Run it only after the cap8192 campaign has finished. It refuses beside a campaign lock, below the card's
free-memory floor, and a second time. About 45 minutes.

Why. The 2026-10-22 benchmark measured a bare single-token forward at 40.5 ms (dynamic cache, short
prompt), about all of generate()'s 37.9 ms per token there, and static-cache decodes at 43.1 ms per token
on a 1,081-slot cache and 80.9 ms on a 9,890-slot one. Replaying one captured decode step removes the
host's per-kernel launch cost without torch.compile or Triton; the part of a step that grows with the
cache (K and V expanded over every slot in every layer) stays.

What runs, once, on the prompts and seed of the 2026-10-22 benchmark (outputs are discarded):
  1. greedy, 256 tokens: HF static cache, then the graph path.
  2. sampled, 1,024 tokens after the 58-token prompt, one seed, in the order static, graph, graph, static.
  3. depth: sampled 8,192 tokens after the 1,699-token synthetic prompt, same seed, under the probe's
     limits (1,500 s wall; stop as soon as one 512-token segment falls below 6 tok/s), in the order static,
     graph, graph, static.
Every run records its tokens/s, its rate per 512 tokens, its steady rate (the median segment rate without
the first segment, which holds the prefill and the capture), peak and reserved memory, this process's
dedicated and shared GPU memory read after the call, and how many generate() calls actually went through
graph_sample on CUDA. A failing run (a capture error, say) is recorded as data and never retried.

Decision rules, fixed before any number exists (applied by the project, not by this script):
  - Identity, per group. Identical means every run of the group finished all its tokens (stopped by
    nothing) and matches the group's first static run token for token. A run that was cut, errored or
    did not go through graph_sample leaves the group undecided, which is not adoptable, and so does a
    second static run that differs from the first (the reference itself is not reproducible). Otherwise a complete
    graph run that diverges makes the graph path a numerics change, which needs its own card amendment
    recording the divergence, as Amendment 2 did for the static cache.
  - Thinking calls (they already use the static cache) may switch to graph_sample in a later card only if
    the depth group is identical, both graph depth runs meet the probe rule (all 8,192 tokens within the
    wall, every segment at 6 tok/s or more, peak at or under the guard), the depth speedup (mean steady
    rate of the graph runs over that of the static runs) is at least 1.2, and both graph depth runs report
    shared GPU memory no higher than the higher static depth run (an unreadable value fails this). Before
    that card is approved, three recorded thinking calls of the campaign (shortest, median and longest
    output) are replayed through graph_sample with their recorded inputs and seeds, and each must reproduce
    its recorded tokens exactly.
  - Pool calls use the growing cache, so for them the graph path also means a static cache: a numerics
    change in any case. The 1,024-token group is recorded for that later decision only.
  - Expected now, as a check on the rules rather than a rule: depth speedup 1.1 to 1.6, short-context
    speedup 1.5 to 3.
  - Never for a running or approved campaign: its sources are bound by the owner's approval.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from gpu_benchmark import (CONFIG, DEPTH, GREEDY, TOKENS, Runner, first_divergence, free_gpu_mib,  # noqa: E402
                           nvidia_state, segment_rates)
from verifier_study.journal import read, save, utc  # noqa: E402

OUT = 'runs/gpu-benchmark-graph'
# (group, settings, runs in order); None settings: the probe's depth limits.
GROUPS = (('greedy', dict(tokens=GREEDY, sample=False), ('greedy_static', 'greedy_graph')),
          ('short', dict(tokens=TOKENS), ('static_%d_a' % TOKENS, 'graph_%d_a' % TOKENS, 'graph_%d_b' % TOKENS,
                                          'static_%d_b' % TOKENS)),
          ('depth', None, ('static_%d_a' % DEPTH, 'graph_%d_a' % DEPTH, 'graph_%d_b' % DEPTH,
                           'static_%d_b' % DEPTH)))
DEPTH_SPEEDUP_BAR = 1.2


class GraphRunner(Runner):
    """The 2026-10-22 Runner; inside `graph_path()` its generate() calls go through graph_sample, and
    `graph_calls` records the device of each call that did."""

    graph_calls = ()

    @contextlib.contextmanager
    def graph_path(self):
        from verifier_study.fast_decode import graph_sample
        calls = self.graph_calls = []

        @functools.wraps(graph_sample)  # generate() reads the signature for the extra keyword arguments
        def counted(model, input_ids, *args, **kwargs):
            calls.append(input_ids.device.type)
            return graph_sample(model, input_ids, *args, **kwargs)

        model = self.lm.model
        model.generate = functools.partial(type(model).generate, model, custom_generate=counted)
        try:
            yield
        finally:
            del model.generate


def steady_rate(rates):
    return statistics.median(rates[1:]) if len(rates) > 1 else None


def benchmark(runner, limits, log=print):
    """Every group once, in the fixed order. A failure is data: recorded, never retried."""
    report = {'environment': runner.environment(), 'gpu_before': nvidia_state(), 'tests': {}, 'identity': {},
              'speedup': {}}
    tests, rows = report['tests'], {}
    depth = dict(kind='long', tokens=DEPTH, wall=limits['soft_call_seconds'],
                 floor=limits['guard_min_tokens_per_second'])

    def measure(name, graph, **kw):
        try:
            with runner.graph_path() if graph else contextlib.nullcontext():
                result = runner.generate(static=True, **kw)
        except Exception as exc:  # capture failure, out of memory
            tests[name] = {'settings': kw, 'error': (type(exc).__name__ + ': ' + str(exc))[:400]}
            log('%-16s error %s' % (name, type(exc).__name__))
            return
        rows[name] = result['rows'][0]
        rates = segment_rates(result['segments'])
        tests[name] = {'settings': kw, 'graph': graph, 'output_tokens': len(rows[name]),
                       'complete': result['stopped'] is None and len(rows[name]) == kw['tokens'],
                       'seconds': result['seconds'], 'tokens_per_second': len(rows[name]) / max(result['seconds'], 1e-9),
                       'segment_tokens_per_second': rates, 'steady_tokens_per_second': steady_rate(rates),
                       'stopped': result['stopped'],
                       'peak_bytes': result['peak_bytes'], 'peak_reserved_bytes': result['peak_reserved_bytes'],
                       'over_guard': result['peak_bytes'] > limits['guard_peak_vram_bytes'],
                       'process_gpu_memory': result['process_gpu_memory'], 'gpu': result['gpu']}
        if graph:
            tests[name]['graph_calls_on_cuda'] = list(runner.graph_calls).count('cuda')
        log('%-16s %7.1f tok/s  peak %.2f GiB' % (name, tests[name]['tokens_per_second'],
                                                   result['peak_bytes'] / 2 ** 30))

    for group, kw, names in GROUPS:
        for name in names:
            measure(name, 'graph' in name, **(kw or depth))
        reference = names[0]
        if reference not in rows:
            report['identity'][group] = {'verdict': 'undecided', 'why': 'static reference failed'}
            continue
        entries = {}
        for name in names[1:]:
            entry = tests[name]
            if name not in rows:
                entries[name] = {'verdict': 'undecided', 'why': 'error'}
                continue
            diverges = first_divergence(rows[reference], rows[name])
            complete = entry['complete'] and tests[reference]['complete']
            routed = not entry['graph'] or entry.get('graph_calls_on_cuda') == 1
            differs = 'diverged' if entry['graph'] else 'reference_not_reproducible'
            entries[name] = {'first_divergence': diverges, 'compared_tokens': min(len(rows[reference]),
                                                                                 len(rows[name])),
                             'verdict': ('undecided' if not (complete and routed) else
                                         'identical' if rows[reference] == rows[name] else differs)}
        verdicts = {e['verdict'] for e in entries.values()}
        report['identity'][group] = {'runs': entries, 'verdict': 'identical' if verdicts == {'identical'} else
                                     'undecided' if verdicts - {'identical', 'diverged'} else 'diverged'}
        steady = {n: tests[n].get('steady_tokens_per_second') for n in names}
        if group != 'greedy' and None not in steady.values():  # every run of the group, or no speedup
            report['speedup'][group] = (statistics.mean(v for n, v in steady.items() if 'graph' in n)
                                        / statistics.mean(v for n, v in steady.items() if 'graph' not in n))
    for name, entry in tests.items():
        if name.endswith('_%d_a' % DEPTH) or name.endswith('_%d_b' % DEPTH):
            if 'segment_tokens_per_second' in entry:
                entry['meets_probe_rule'] = (entry['complete'] and not entry['over_guard']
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
                  guard_peak_vram_bytes=cfg['limits']['guard_peak_vram_bytes'], depth_speedup_bar=DEPTH_SPEEDUP_BAR)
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
                      'speedup': report['speedup'],
                      'identity': {group: v['verdict'] for group, v in report['identity'].items()}}, indent=1))


if __name__ == '__main__':
    main()
