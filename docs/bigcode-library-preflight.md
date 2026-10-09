# BigCodeBench development-library preflight result

2026-10-08. Source freeze `9a49292d5f55146a3dec560e3050acf3357ae2de` preceded [workflow37783663806](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/37783663806). One attempt, no post-execution repairs. This batch validates dependencies for the fixed48 development IDs using synthetic inputs only; no actual task programs, hidden tests, solutions or final prompts were read or executed.

| Check | Passed | Blocked | Meaning |
|---|---:|---:|---|
| Module imports |26/26|0|25 declared third-party roots plus TensorFlow CPU backend import|
| Small synthetic API operations |8/8|0|CSV/statistics/plotting/ML/NLP/web-context/image/Excel API checks|
| Asset availability |0/2|2|NLTK stopwords corpus and Tesseract executable absent|

All36 scheduled checks ran. No timeout, container OOM or live child process remained. Missing assets are recorded as blocked_asset, not a model error or permission to exclude tasks. These passes do not establish that all48 hidden suites are valid or that any candidate solves a task. No accuracy was measured.

82 installed distribution versions exactly match the fixed requirements/constraints; pip check reports no broken requirements. Python3.10.22 Linux, CPU-only tensorflow-cpu2.11.0 (an explicit substitution for upstream tensorflow), Keras2.11.0, NumPy1.21.2. Flask-Mail0.9.1 remains the upstream version: its one fixed SHA/length-verified sdist was built into a wheel inside Docker; installed wheel hash matches retained build provenance. All other runtime installs used binary wheels. Full pip reports include artifact hashes. Image ID: `sha256:4b0e98391f4a1f3f4e0d57a64aa6f993366eb1a86091fd2260611c5f4f6f1861`.

Container inspection confirms network none, read-only root, nonroot65534, dropped capabilities/no-new-privileges,2CPU/3GiB memory+swap,128PIDs and512MiB tmpfs, with only the output directory mounted. Warnings are Flask/Werkzeug version-attribute deprecation and TensorFlow oneDNN/CPU-feature messages. The oneDNN note matters for future numerical tolerances/environment matching; it is not an observed failure or reason to change this completed batch.

Build step57s, driver19.4237s (sum of36 probe durations19.3660s), GitHub job span80s. Workflow step timestamps have whole-second precision; driver/container measurements are more precise. Zero model calls/output tokens/GPU seconds/paid API calls. Actions currency charge was not queried, so total cost is not claimed to be zero.

66 host-safe contract tests pass. The reproducible saved-only audit verifies126 source/provenance/status/cost/isolation checks. A separate same-family, nonblind agent reviewed raw artifacts; this is not independent peer review. Reproduce without running probes:

```text
python -B runs/bigcode-library-preflight-20261008/audit_results.py
```

Next: freeze a bounded asset-only follow-up with fixed official corpus/engine/language provenance and explicit offline behavior for public task655's top-level download call. Do not silently patch generated code, drop affected tasks, or treat every ImportError as an environment failure: a candidate-created invalid import is a candidate error in a validated environment. Then freeze real-task scorer validity/missingness, numerical/time limits and the [all48 generation comparison](bigcode-development-design.md). Existing public enrollment, core synthetic and this dependency batch are complete and need no redispatch. GPU free8967/8901MiB observed before this batch was below the unchanged9216MiB generation guard. Final100, reserve78 and completed MBPP confirmation remain untouched.


## October9 asset follow-up completed

The six frozen offline asset contracts all pass in [workflow37936827034](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/37936827034), source `722b5c5`. The two previously known missing assets are now supplied; this does not establish all48-task scorer validity or model accuracy. The native NLTK downloader returns False offline by default, True when explicitly configured with the pinned local index, and rejects unknown corpora. Its original function is retained. English stopwords has198 entries. Tesseract5.3.0 recognizes the fixed synthetic image as `TEST 123`; eng/rus/osd files are hashed, but Russian and OSD recognition were not tested.

The final Debian20250901 snapshot preserves every originally selected root asset version/hash and supplies libgomp1 compatible with the immutable base GCC.57 additional packages install, with no existing dpkg version changes/removals;82 Python distribution versions and same-build parent metadata remain unchanged. The parent image was rebuilt: Flask-Mail0.9.1's wheel hash differs from October8 despite the same pinned sdist/version/build tools. Exact cause is unestablished; do not claim byte-identical images or wheels. Runtime inspection again verifies nonroot, network none, read-only root and the fixed resource restrictions. APT downloads ran as root inside BuildKit because the `_apt` user could not access the bounded temporary directory; warnings are retained, not a relaxation of runtime isolation.

Both failed attempts remain in `runs/bigcode-asset-preflight-20261009`: first stopped on a BuildKit `/.dockerenv` assumption, second on the old snapshot's GCC dependency. The two documented repairs consumed the allowed retry budget. Final build76s/driver3.7059s/job84s; all three build steps209s and job spans223s. These durations overlap and must not be added together. Zero model calls/tokens/GPU/API; Actions currency was not queried.72 host contracts and199 saved-only consistency checks pass. Full archive bytes are validated by the runtime builder but not bundled/rehashed by the saved-only audit. Reproduce the latter with `python -B runs/bigcode-asset-preflight-20261009/audit_results.py`.

This asset batch is finished; do not dispatch it again. Next freeze the actual scorer's validity/unknown-outcome rules, full-cohort denominator, environment and deadlines, then the fixed48-development reasoning-versus-budgeted-iid comparison. Set upstream `TF_ENABLE_ONEDNN_OPTS=0`, `TZ=UTC` and `OMP_NUM_THREADS=1` before first relevant library import; the earlier standalone TensorFlow probe used oneDNN1 and is not a scorer-equivalence check. Use official240s task timeout, not the synthetic1s override or broken string environment path. Exact generation/scoring ceilings and source/prompt/model fingerprints still need freezing; `suggested-next-comparison.json` is recommendation only. Rechecked local freeGPU8850MiB is below9216MiB; no model job started. Confirmation180, reserve78 and external final100 remain untouched by this batch.
