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
