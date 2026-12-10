# TODO131 — the report: a page with its plots

TODO130 closed the loop. V0–V16 have pages: the campaign ran its 8 h
(993 cells, 0 errors), the library audit read 0 gaps over 870 boxes, the
`digits` screen matched the claim's five seeds on 14 of 14 arms, and one
law fix closed 33 of 41 chance-level arms. The lab is a working loop,
not a library of claims; `TODO131.md` is one slice wide.

**What TODO130 did not do is show the result.** The pages are tables;
the claims are one line each; the remarkable results are scattered over
16 files. This plan renders them: an example report, with plots, that
names what is remarkable and what is not.

## What the execution taught (enforced, not re-learned)

| lesson | one home |
|---|---|
| a screen spends 2 seeds, a claim 5 | `space.SCREEN_SEEDS`, `stats.MIN_SEEDS`; `report` refuses n<5 |
| a closure names its n; the evidence is the moved row | `defects._close`, `_campaign_page` |
| a timeout is named, never a closed cycle | `_campaign_page` |
| a training retest closes no rule's refusal | `defects._training` |
| the library is the index: a task row, a primitive row per axis | the capability freeze; V14's 0 gaps |
| an illegal box is quarantined, never trained | `triage.rule_for_box`, `quarantine` |
| the queue's price is the box's, not the arm's | V15's 53 legal moves per arm |
| a partial retest is the defect it was | `CellResult.clears` |

The first two lessons were defects found *by* the execution: a retune
could close a below-bar arm on an unmoved cell (V9, `defects.law_fix`), and
`resolve_box` closed a rule's refusal on a green row (`defects._training`).
The other five held.

## W0 — the example report, with plots (1 day)

One script renders one page and its figures from the stores:

```text
uv run python scripts/reports/todo131_report.py \
  --store results/lab/todo130/v1.sqlite3 \
  --store results/lab/todo130/digits.sqlite3 \
  --out docs/report/todo131
```

`report.md` + `figures/*.png` (matplotlib, `computronium.visualization`):

| figure | reads | shows |
|---|---|---|
| effect tensor | `report.tensor` | primitives × tasks, cells claim / coordinate / negative |
| profiles | `report.profiles` | per-task ruler distribution against its bar |
| the screen | `digits.sqlite3` | the 2-seed verdict vs the 5-seed verdict, 14 of 14 |
| the law fix | `digits.sqlite3` | 33 closed of 41 chance-level arms; 8 open, by axis |
| the campaign | `v1.sqlite3` | cells and open defects per task over 8 h; the 0 timeouts |
| the library | the freeze | 75 primitives × 6 axes; 0 unresolved boxes |

### The remarkable results the report names

1. **The first claim**: `geometry=attention` at `digits`, +0.0939
   [+0.0356, +0.1483], p=0.0463, MDE 0.0569, five paired seeds — the
   only contrast in the ledger with a CI, a p-value and a pre-registration.
2. **The screen is a valid dev unit**: the 2-seed verdict agrees with the
   claim's 5-seed verdict on **14 of 14** arms read at both — the reason a
   screen can spend 40 % of a claim's cells.
3. **A chance-level ladder point learns under a moved law**: 33 of 41
   `digits` arms closed, and `schedule_free` at `step_size=0.1` read 0.0917
   under feedforward and 0.6806 under attention.
4. **The law fix at a claim-strength read**: 7 of 20 `breast_cancer`
   arms closed at five seeds.
5. **The library is closed under its index**: 870 boxes and 5 tasks
   resolve in 75 primitives, 0 gaps (`test_an_illegal_box_is_quarantined`
   is the other direction).
6. **What is not a result**: 131 open defects, 0 timeouts, 0 job errors —
   the queue is work, not a page. The `char_ngram` 18 error causes
   (3 distinct raises) are the next defects, not a claim.

Rules: a report is a query, not a table; every figure names its store,
task, seeds and n; a figure that reads a screen says "screen, n=2"; a claim
in the report names CI, p, MDE, n and the pre-registration; the report is
byte-reproducible from the same stores (a lock).

Locks:

- `tests/unit/visualization/test_the_report_renders_every_claim.py`
- `test_a_figure_names_its_store_task_and_seeds.py`
- `test_the_report_is_byte_identical_to_the_stores.py`

## W1 — the screen for the 8 open `digits` arms (1 day)

V15 names 424 legal one-axis moves (53 per arm, all on substrate,
geometry, plasticity and dynamics). Name one candidate per arm — the
cheapest legal screen — run it at `space.SCREEN_SEEDS` (2), and close or
refuse each. A claim (5) only after a screen closes the arm. The probe is
`scripts/probes/todo130_candidates.py`.

## W2 — the 18 `char_ngram` error causes (1–2 days)

Three distinct raises are real code defects, not ledger work:

```text
the size of tensor a (96) must match the size of tensor b (32)   x2
Training failed: a Tensor with 4 elements cannot be converted   x2
RuntimeError: Unexpected error within the Pool                   x1
```

Reproduce each with a probe that spends one cell, fix it or quarantine
its box with a lock, and close the defect on a moved retest. The other 15
error causes are rule refusals (`predictive_settling_credit`, …) — already
quarantined, keep.

## W3 — the two reopened arms (1 day)

Their geometry move clears 2 of 5 seeds, so they close only on a law
change that moves every seed — a new mechanism, screened (W1) before its
claim.

## W4 — a resume, only if needed

The campaign's store is the checkpoint. A resume spends only the pending
cells, so W1–W3 never re-run an 8 h campaign to answer one screen.

## Bans

- No fixed report per question; a report is a query over the stores.
- No figure without its store, task, seeds and n.
- No claim at a screen's seeds; no screen at a claim's price.

## Definition of done

```text
W0 the example report: report.md + figures, every claim named    (first)
W1 the 8 digits arms: one named mechanism, screened at 2 seeds
W2 the 18 char_ngram error causes: fixed or quarantined, one lock each
W3 the two reopened arms: a law change screened, claimed at 5
W4 a resume only if W1-W3 needs cells
```

## Success metric

```text
claims in the report with CI, p, MDE, n : claims without one     (target 0)
figures naming store/task/seeds/n      : figures without        (target 0)
screen verdicts disagreeing with 5     : arms read at both       (target 0)
char_ngram error causes open          : fixed or quarantined     (target 0 of 18)
library boxes resolving in the freeze : unresolved              (target 0)
```
