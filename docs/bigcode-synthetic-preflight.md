# BigCodeBench synthetic evaluator preflight — 2026-10-06

The core adapter passes all14 frozen synthetic contracts and the separate timeout-environment API probe after two documented engineering repairs. This removes one blocker to external evaluation preparation. It is not a benchmark score, accuracy improvement, full148-task environment validation or external replication.

Evidence: [run directory](../runs/bigcode-synthetic-preflight-20261006), [protocol](../runs/bigcode-synthetic-preflight-20261006/protocol.json), [successful workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/37470603852). Source freeze `ffda6c939b52b383d0dd756d33de2c530954cd8c` preceded the final run. No benchmark rows, reference programs, hidden suites, labels or model generations were read. MBPP confirmation and reserve remain untouched.

| Synthetic condition | Upstream raw status | Observed diagnostic |
|---|---|---|
| Correct scalar; NumPy numeric result; PNG/cache; temporary file; root-write denial; network denial | pass (6 cases) | Six valid synthetic passes |
| Wrong value | fail | Assertion failure |
| Runtime ValueError | fail | Runtime error |
| Syntax error | fail | Syntax error, separately identified inside container |
| Missing synthetic module | fail | Import error; upstream does not expose a distinct environment status |
| Top-level infinite loop | timeout | Timeout; one orphan Python process observed in its worker group and removed |
| Infinite loop inside a unittest method | fail | TimeoutException recorded as a test error |
| Empty test class | pass | Invalid measurement: zero tests |
| All-skipped test class | pass | Invalid measurement: one test, one skip |

Setting `BIGCODEBENCH_TIMEOUT_PER_TASK="1"` raises TypeError before evaluation because the upstream API compares a string with a float. This API probe is separate from the14 fixtures. These observations justify explicit suite-validity and environment diagnostics before any model scoring. They do not authorize treating arbitrary import failures as evaluator errors: a model's incorrect import can itself be a wrong answer, so real-task attribution needs a separately frozen rule.

The [generic official source](https://github.com/bigcode-project/bigcodebench/tree/09dd993f46c3fbf3a799465bb96d524edcb0b199) remains unchanged, with nine source/license/config files verified against original network bytes. Only the minimal import closure is loaded; the upstream data-loading Dockerfile is retained as reference, never executed. Python3.10.22 uses a pinned Linux amd64 image; NumPy1.21.2 and Matplotlib3.7.0 match upstream requirements, with fixed core transitive versions and saved wheel hashes/pip reports. This excludes most of the full benchmark's libraries and assets.

Synthetic instrumentation is explicit: imported TIMEOUT_LIMIT1.0 rather than native240 seconds, a TestResult count observer, and an in-container parse check. The final outer wrapper captures logs to bounded tmpfs files, waits on its worker, kills that exact process group and checks for remaining live members. All14 post-cleanup groups are empty, and the container exits0 without OOM. A group check does not certify processes that create other sessions; container teardown remains the final boundary. Docker inspect confirms network none, read-only root, UID65534, no capabilities, no new privileges,2CPU/3GiB/no extra swap, pids128, tmpfs512MiB and only the result directory mounted writable.

| Attempt | Outcome | Preserved evidence / change |
|---|---|---|
| 1, `37469732537` | Build failed; no fixtures executed | Base wheel0.46.3 requires packaging>=24.0; our23.0 pin failed pip check. Changed only packaging to24.2. |
| 2, `37470085283` | All14 executed;13 contracts passed | Top-level loop returned raw timeout at3.148s and worker exited0, but inherited pipe EOF caused the15s outer watchdog. Original raw timeout retained; changed only outer capture/cleanup. |
| 3, `37470603852` | All14 contracts passed | Same cases, expected statuses, upstream code, budgets and isolation. Recorded one orphan Python process before top-level-loop cleanup and none after. |

The successful fixture pass takes17.63 seconds; both executed passes consume46.73 fixture seconds. The three Actions jobs span approximately108 seconds in total, including48 seconds of build steps. These are observed step durations, not billed minutes or CPU utilization. Model calls/tokens/GPU time/paid API cost are zero; hosted-runner monetary charges were not queried. Both failures and all original protocols remain saved. A transient first-dispatch404 was followed by a read-only registration/no-duplicate check before a successful request.53 host contract tests pass; host tests do not execute candidates.

Next: acquire only an authorized public-field projection of the pinned external version, determine library/asset requirements and public-trigger portability, and freeze metadata-based development/final enrollment before model outcomes. Protected fields must stay out of prompts, task selection and the agent's inspection. Do not pool versions or Full/Hard overlapping tasks. This2024 dataset remains a cross-domain replication axis, not a post-checkpoint or contamination-free benchmark. The synthetic classifier is deliberately narrow and must not be promoted unchanged into real-task scoring; scoring needs prospective treatment of empty/skipped suites, environment readiness, deadlines and failures. No further repair or rerun of this completed synthetic batch is needed.
