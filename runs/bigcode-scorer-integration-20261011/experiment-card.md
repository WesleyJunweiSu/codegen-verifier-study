# Selected scorer integration: prospective card

Parent: bigcode-budget-development-20261010; source commit recorded by Actions after freeze.
Question: does the selected-answer adapter implement the frozen validity and unknown-outcome rules using the native 240-second evaluator and full asset environment?
Strongest alternative: raw pass can mean an empty, skipped or prematurely stopped suite. Literal controls directly exercise those cases; this is measurement validation, not evidence for reasoning gains.
Eight fixed synthetic tasks, 16 planned program evaluations (cap18), no dataset/task/reference/test projection. Positive/null/ambiguous result decides whether this adapter is usable or needs an operational repair. No scientific independent-task count or accuracy estimate.
Arms: literal reference first; reasoning/iid names are placeholders for literal programs, not generated outputs. Skip both candidate executions when reference invalid. Missing selection differs from incomplete generation. Keep original upstream sources unchanged.
Environment: inherited pinned Python3.10,82 packages and offline assets; native TIMEOUT_LIMIT240, outer255, native RLIMIT disabled; Docker2CPU/3GiB/128PIDs, nonroot/read-only/no-network/no-new-privileges/capdrop. Numerical env before imports, random/NumPy seed0, original NLTK function with local index.
Budget per attempt: build540s, driver600s, container630s, job23min, <=18 programs; no GPU/API/model calls or dollars. At most one operational repair after an initial failed attempt, both artifacts retained. No real-task scoring retries authorized by this synthetic policy. Do not shorten program clock when <262 seconds remain.
Primary acceptance: all8 predefined outcome/reference-validity contracts, no worker/observer/cleanup failure for executed programs; source/fixture/environment and native settings audited. Raw output and complete suite counts saved. Failed/unknown contracts retained, no sample replacement. No uncertainty intervals for synthetic tests.
Allowed changes: new scorer/helper tests, synthetic config, thin Docker/workflow, this run and documentation. Existing generation source/config remain immutable.
Limitations: not an adversarial evaluator; Python monkeypatch observer shares candidate process. No actual255-second watchdog case in this small batch (budget/outer-vs-native classification tested statically). Real-task transport, selection-seal verification and four-batch aggregation remain gated. No final100/reserve78 access.
Result: pending.
