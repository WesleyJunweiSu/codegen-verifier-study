# Task C: sensitivity bounds for unknown outcomes

Status: **IMPLEMENTED, saved-only** (2026-10-19). Chosen by the owner on 2026-10-19 together with [task A](reasoning-survival-design.md). It adds a reporting layer and changes no scored outcome, decision or primary bound.

## Why

Every analysis here keeps unknown task-arm outcomes (lost or never-started calls, scorer infrastructure failures, invalid references) in the denominator and reports worst-case identification bounds. Those bounds are honest but often uninformative: October17 gives -31.25 to +25.00 percentage points. The unknowns do not all have the same cause. A never-started call is unlikely to depend on the answer it would have produced, while a lost generation might.

## Method

A simplified, covariate-free adaptation of Rubinstein, Agniel, Han, Horvitz-Lennon and Normand, "Bounding causal effects with an unknown mixture of informative and non-informative missingness" ([arXiv:2411.16902](https://arxiv.org/abs/2411.16902); J. Causal Inference 2026).

- Each unknown cell is either non-informative, meaning missing at random given the other arm's observed outcome on the same task, or informative, meaning any value in [0, 1].
- Which cells are informative is unknown. The sensitivity parameter lambda caps their share. The bound takes the worst arrangement, so it is sharp under this model.
- lambda = 1 reproduces the existing worst-case bounds exactly; a test checks this against the October15 and October17 saved analyses. lambda = 0 is a stratified missing-at-random point estimate, never a primary result.
- Two prespecified curves: all unknowns eligible (primary), and only generation-level unknowns eligible (secondary).
- Summaries: the bound at each lambda on a fixed grid, the breakdown lambda (smallest grid value whose interval contains zero), and task-bootstrap endpoints as descriptive sensitivity.

## Files

`src/verifier_study/missingness_sensitivity.py`, `scripts/analyze_unknown_sensitivity.py`, `configs/unknown-sensitivity.json`, `tests/test_missingness_sensitivity.py`; output [unknown-sensitivity-results.md](unknown-sensitivity-results.md) and `reports/unknown-sensitivity-20261019.json`.

## Status by analysis

- **October15 and October17: retrospective.** Both were scored and reported before this method existed, so their curves are sensitivity summaries, not new evidence. The October17 filler arm stays a broken control: its soft-wall stops are recorded failures, and this method does not touch them.
- **iid pool c1: prospective.** The contrasts, grid and curves are frozen in the config before c1 scoring. The input path is added by an amendment commit once the committed analysis exists, without changing anything else.

## Limits

No covariates, so the non-informative part is MAR only within the other arm's outcome. The sensitivity parameter is a share of cells, not a probability model of the missingness mechanism. Bootstrap endpoints are not confidence-set coverage.
