# TODO168 Next Brief

**Starting code version:** `39545378f21c5ce6` (commit to be made)
**Results dir:** `results/exp/` (archived baseline before TODO167:
`results/archive/todo166/results-exp-20261225.tar.gz`)

## What TODO167 established

- Compiled lazy settle is ~4× faster on CUDA; 10 lazy cells re-measured,
  store-wide `unattributed` and `blocked` are 0.
- Confirmed claims: `recurrent`/`copy_task` (+0.1348 val_acc, n=100),
  `attention`/`char_ngram` (+2.6659 ppl, n=10), EWC on `split_mnist`
  (−0.2427 forgetting, +0.1644 mean_final_acc, n=5).
- Powered negatives: `closed_form_ridge`/`char_ngram` (+0.3846 ppl < 1.35),
  EWC/SI on `permuted_mnist` (−0.28 mean_final_acc at default penalties).
- 12-task coverage gate PASS; plan gate PASS; capabilities 70/70 measured.

## Highest-value next work

1. **Continual competitor hooks**: add trainer-level LwF distillation and
   replay-buffer hooks so they can be compared with EWC/SI on equal footing;
   investigate SI's `Ω = W/(Δ² + ε)` blow-up (adaptive ε or trust region)
   before re-running uncapped `permuted_mnist`.
2. **Claim-gate hygiene**: make `scripts/todo167_freeze_confirm.py` (or a
   general `comp confirm` preflight) check paired `direction_check_before`
   and `two_fresh_disjoint_lists` **at header-freeze time**, so unfresh or
   unpaired seed lists are refused before spending rows.
3. **Whole-35-task coverage**: the 12-task panel gate is PASS; whole-store
   coverage still has 94 `not_measured` and 604 `thin` (legal 1623).
4. **Unmapped primitives (Strategy C)**: incidentally mapped by the panel
   wave, but no dedicated rung 0–2 sweep of low-measurement primitives.
5. **H7 interaction confirm**: still descriptive (n=5, mnist/pubmed only);
   reopen with a pre-registered factorial if the science queue calls for it.

## Known constraints

- Use `uv run ruff` (0.17.5); global `ruff` 0.15.9 rejects the legacy
  `line-too-long` ignore in `pyproject.toml`.
- `pyproject.toml` and `computronium/` are in the code-version fingerprint:
  do not edit them while a `comp measure` batch or `comp loop` supervisor is
  live, or the batch will refuse further rows on version mismatch.
