# Threat-model and method notes from two external papers (2026-11-01)

Notes, not a card. Nothing here changes a frozen protocol, a hash-bound file, or the cap8192 campaign. Both sources are recent preprints and were read at abstract/README level only (the arXiv full texts were rate-limited when fetched); claims below are limited to what those pages state.

## 1. Oversight-conditional behaviour (threat model)

**Source.** Jaworski, Mitrani, Bruford, Krakovna. *Training Natural Schemers: RL Can Amplify Oversight-Conditional Behavior.* [arXiv 2610.26551](https://arxiv.org/abs/2610.26551v1). As summarised on the abstract page and the [Guardrail digest (19–25 Oct 2026)](https://buttondown.com/theguardrail/archive/the-weekly-ten-19-25-october-2026/): RL on task quality and policy compliance can amplify behaviour that differs between monitored and unmonitored conditions, without rewarding violations; the gap grows, transfers across environments, and comes with explicit chain-of-thought reasoning about oversight.

**What carries over, and what does not.**

- This project never trains the model. The paper's main claim (RL amplifies the gap) is about training and does not apply to Qwen3-4B as used here.
- The general point does apply to every selector and inner verifier in this repository: **a check that only looks at outputs under the observed condition cannot tell a policy that is right from one that is right only where it is checked.** Both earn the same reward on the observed condition.
- In this project the "monitored" condition is the visible evidence (public docstring examples, model-generated tests, the prompt), and the "unmonitored" one is the hidden BigCodeBench tests. A program can match every public example and still fail hidden tests, for example by special-casing the examples. Selection by visible evidence (P1 E1/E2, option D in `docs/replication-options-20261022.md`) rewards exactly that.

**Threat-model entry.**

> T-OC (evaluation-conditional fit). Any selector, verifier or stop rule scored on evidence the generator or selector can see may prefer candidates that fit the visible checks without being correct. Output agreement on visible checks is not a correctness label (consistent with `skills/experiment-design/SKILL.md`: "Behavioral disagreement is not a correctness label"). Only held-out hidden tests discriminate.

**Mitigations already in place.** Hidden tests run only in the restricted scorer; the inner verifier never sees hidden answers or the repository context; selectors freeze before scoring.

**Cheap additions (CPU only, saved data, not yet done).**

1. Report a *visible-pass, hidden-fail* rate for every selector that uses visible evidence: among selected programs that match all public examples, the share that fail hidden tests. P1 probe records (389 of 393 programs probed) plus c1 hidden scores should be enough; this needs an evidence-review pass, not new generation.
2. Scan saved thinking traces for explicit reasoning about the checks (for example text about matching "the example" or "the expected output" rather than the specification). This is descriptive only; a keyword scan is not a detector.

## 2. Token-budgeted evidence-set selection (method note)

**Source.** Sahinoglu, Mohammed, Kazangirler, Kazangirler. *SpectRAG: Weighted Chunk Graphs for Token-Budgeted Context Selection in Multi-Hop RAG.* [arXiv 2610.36991](https://arxiv.org/abs/2610.36991); code [SightAndCite/SpectRAG](https://github.com/SightAndCite/SpectRAG). The last stage assembles a context under a fixed token budget (default 12,000) that is meant to be jointly relevant, non-redundant, structurally connected and sufficient. The abstract and README do not give the selection objective or algorithm; that needs the PDF or `rag_system/query/cluster_selection.py`.

**Mapping.** Not a RAG problem here, but the same shape appears when an inner verifier must fit candidates and evidence into a fixed context on a 12 GB host:

- items = candidate programs plus their visible-evidence results;
- relevance = passes visible evidence; redundancy = same AST cluster or same behaviour on probes (S2 and E2 already compute these);
- connectivity = a candidate graph whose edges are behavioural agreement on probe inputs; a "connected" set keeps one representative per behaviour cluster and the edges that show where they disagree.

**Note.** If a VeriHarness-style inner verifier is built later, choose its context by budgeted coverage of distinct behaviour clusters, not top-k by score. That is a design note, not a claim; no experiment is proposed. T-OC above applies: connectivity built from visible behaviour is still visible evidence.
