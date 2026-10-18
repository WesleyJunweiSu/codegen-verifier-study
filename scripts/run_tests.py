"""Run the CPU-only contract tests with the repository paths configured.

    python -B scripts/run_tests.py            # all tests
    python -B scripts/run_tests.py trace      # modules whose name contains 'trace'

Two tests need transformers / pyarrow and are skipped automatically when those
packages are absent. No model calls, task execution or Docker.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
for name in ('src', 'scripts', 'tests'):
    sys.path.insert(0, str(ROOT / name))

NEEDS = {'test_bigcode_hidden_projection': 'pyarrow'}
NEEDS_TEST = {('test_bigcode_budget', 'test_generation_checkpoint_seal_and_costs_with_fake_backend'): 'transformers'}


def main():
    pattern = sys.argv[1] if len(sys.argv) > 1 else ''
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    skipped = []
    for path in sorted((ROOT / 'tests').glob('test_*.py')):
        module = path.stem
        if pattern and pattern not in module:
            continue
        if module in NEEDS and importlib.util.find_spec(NEEDS[module]) is None:
            skipped.append((module, NEEDS[module]))
            continue
        tests = loader.loadTestsFromName(module)
        for group in tests:
            for case in group:
                key = (module, getattr(case, '_testMethodName', ''))
                if key in NEEDS_TEST and importlib.util.find_spec(NEEDS_TEST[key]) is None:
                    skipped.append((module + '.' + key[1], NEEDS_TEST[key]))
                    continue
                suite.addTest(case)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    for name, dependency in skipped:
        print('skipped (missing %s): %s' % (dependency, name))
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
