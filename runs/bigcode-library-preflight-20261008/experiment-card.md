# Development-library execution preflight

Run: bigcode-library-preflight-20261008. Parent: bigcode-public-enrollment-20261007; source before changes ec4366ae19a32acd1df5b056ce00c3b688ebf6f8.

Question: can the libraries declared by the fixed 48 external development tasks import and execute minimal operations inside the restricted CPU evaluator? The strongest alternative to a future low code score is an invalid runtime, not deficient reasoning. This is an engineering prerequisite, not an accuracy experiment.

Scope: 26 module imports (25 declared roots plus TensorFlow backend), eight fixed synthetic API operations, two separately reported asset checks. Zero benchmark programs, task tests, solutions, labels or final prompts enter the image. Independent benchmark outcome count = 0. All 48 enrolled development tasks remain; there is no dependency-based exclusion or resampling. The private opaque source parquet and public prompt cache are not copied.

Environment: fixed Python 3.10 Linux amd64 base from the completed core preflight. Direct library versions follow the vendored upstream requirements where pinned; regex is explicitly fixed because upstream left it unpinned. tensorflow-cpu==2.11.0 is a documented CPU-only distribution substitution for tensorflow==2.11.0, with keras==2.11.0. All transitive constraints are candidates until resolver/pip-check/runtime verification. Flask-Mail==0.9.1 has no upstream wheel: its fixed URL/size/SHA sdist alone may be built into a wheel with pinned build tools; every other package requires a wheel. This is not a claim of full upstream environment equivalence.

Controls: fresh subprocess and scratch directory per probe, fixed small synthetic inputs, no benchmark imports. Runtime network none, read-only root, no capabilities, no-new-privileges, UID/GID65534, 2 CPUs, 3 GiB memory/swap, 128 PIDs, 512 MiB tmpfs. Only output directory mounted. Build may download pinned dependencies; runtime cannot download. No Tesseract or NLTK corpora are installed in this batch: asset checks report absence as blocked_asset rather than a pass or code error. A later asset policy is required, including the public task with a top-level download call.

Budget: 540-second build; 180-second driver with ordinary per-probe30s/heavy90s bounds capped by remaining time; 210-second container watchdog; 15-minute job. One initial attempt and at most two documented operational repairs. Repairs cannot drop failing probes, relax isolation/resources, bump scientific dependencies silently or use hidden task contents. Preserve each failed attempt and original protocol. Zero model/GPU calls, zero paid API/GPU spending; Actions runner job durations recorded.

Primary endpoint: per-probe status and exact dependency/API errors, not a scalar benchmark score. Retain all 36 scheduled probes in the denominator; failures/timeouts/not_run_budget remain visible. Asset failure is distinct from package operation failure. Import/API success is necessary but insufficient for real-task scorer readiness. No statistical significance or accuracy interval applies to these deterministic engineering checks.

Freeze source hashes before dispatch; save image identity, pip reports/wheel hashes, pip freeze/check, build/runtime logs, per-probe duration/stdout/stderr, container isolation, GitHub source SHA and job metadata. Host tests inspect contracts only and never execute synthetic programs.

Decision: package failures lead to bounded documented environment repairs; successful API probes plus absent assets lead to an explicit asset/scoring validity freeze before real generation. Preserve non-oracle selection, all-task denominators and missing-outcome bounds in the next scientific protocol. Stop after the completed reviewed batch or exhausted repair budget. No reserve78/final100/confirmation consumption.

Result: pending.

Completed result (2026-10-08): first workflow37783663806 succeeded with26/26 imports,8/8 operations and2/2 blocked_asset checks; no repairs after execution.82 fixed distributions and pip check verified. Build57s, driver19.4237s, job span80s.126 saved-artifact checks plus same-family critique pass. No benchmark accuracy/readiness claim. See analysis.json and result-review.json; source freeze9a49292 precedes dispatch.
