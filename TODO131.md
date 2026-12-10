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

## Progress (2026-12-10, first pass)

| slice | status | evidence |
|---|---|---|
| W0 the example report | **done** | `docs/report/todo131/report.md` (re-rendered after W2: 1247 cells, 183 defects, 6 figures, 0 cells spent); `scripts/reports/todo131_report.py`; `computronium/visualization/lab_report.py`; the three locks in `tests/unit/visualization/`; the six claims: first +0.0939 [+0.0356, +0.1483], p=0.0463, MDE 0.0569, n=5; screen 14 of 14; digits 33 of 41; breast 7 of 20; 75 primitives × 6 axes; 104 open, 0 timeouts, 0 job errors |
| W1 the 8 `digits` arms | **done** | `docs/pilot/todo131/W1.md`; `results/lab/todo131/w1-screen.log`: `plasticity=closed_form_ridge` at 2 seeds, 8 arms, 16 cells, 0 closed, 8 open; the 8 candidates collapse to 2 read-outs |
| W2 the `char_ngram` error causes | **done** | `docs/pilot/todo131/W2.md`; `scripts/probes/todo131_raises.py` reproduced 5 real raises; one declared gate + one pool retry; `scripts/probes/todo131_retest.py` closed 35 error causes (`char_ngram` 18, `cartpole` 17): 0 open errors; two locks |
| W3 the 2 reopened arms | **next** | `geometry=attention` clears 2 of 5; a different move screened at 2 seeds, then a claim at 5 |
| W4 a resume | after W3 | the store is the checkpoint; a resume spends only the pending cells |

What W0 learned while rendering (the page exposed it):

- **a claim is the reference's moved row, not a label's pool.** `report.contrasts`
  pools every `geometry=attention` arm at `digits` into a negative coordinate;
  the V6 claim is the reference box moved once, at five paired seeds. The first
  claim is now `_first_claim`, and `cifar10`'s `update=ortho_adam` (n=6) is a
  confirmation, not the first claim.
- **the screen's task is its law-fix queue, not its largest defect count.**
  `cartpole` has 66 open defects but no five-seed screen; `digits` has 41
  chance-level arms and 14 screen arms. `_screen` ranks tasks by resolved
  defects, then by defects.
- **the campaign's hours are declared, not derived from cell timestamps.**
  The cells span 12.0 h; `results/lab/todo130/campaign.md` declares 8 h.
  `_declared_hours` reads the declaration and the figure plots the span.
- **the law fix is 41 chance-level arms, not 43 resolved boxes.** The two
  quarantines sit beside the 41: the figure's bars name 33 closed and 8 open,
  and the report says `2 quarantined` separately.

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
| the composer asks the declared space before it composes | `search_space.task_refusal`, `evaluate._compose_cell` |
| a lane refusal is named by its rule, not by its batch message | `triage.rule_named`, `rule_for_box(box, task)` |
| a dead pool is a fresh pool, not a cell's row | `pool._run`; `test_a_dead_pool_is_not_a_cell_error.py` |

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

## W1 — the screen for the 8 open `digits` arms (1 day) — DONE

V15 names 424 legal one-axis moves (53 per arm, all on substrate,
geometry, plasticity and dynamics). Name one candidate per arm — the
cheapest legal screen — run it at `space.SCREEN_SEEDS` (2), and close or
refuse each. A claim (5) only after a screen closes the arm. The probe is
`scripts/probes/todo130_candidates.py`.

Executed (2026-12-10): `comp law --task digits --level
plasticity:closed_form_ridge --seeds 2` — 8 arms, 16 cells, 0 closed,
8 open (`docs/pilot/todo131/W1.md`). The candidate is the move with the
best prior (0.8917 at five seeds on the reference) and the cheapest
measured cell (4.7 s); it refuses because it replaces the readout (the
8 boxes read 2 rows), so the arm's `update` law no longer moves the
score. The next screen names `substrate=analog` — the reference's 0.3656
at five seeds — since `plasticity` and `geometry=attention` are spent.

## W2 — the 35 error causes at `char_ngram` and `cartpole` (1–2 days) — DONE

Five real raises, not 35:

```text
the size of tensor a (96) must match the size of tensor b (32)   x2
Training failed: a Tensor with 4 elements cannot be converted   x2
RuntimeError: Unexpected error within the Pool                   x1
```

All four tensor/shape raises are one layout: a flat sample folded into
rows by `conv`/`causal_transformer`, and the Pool row is a dead pool at
`scheduled` time. The declared space already refuses the four boxes
(`geometry × task shape`, `geometry × task token-lane`); the composer
did not ask, so one gate (`search_space.task_refusal`) now runs there,
the task-rule names are `illegal` in `triage`, and a dead pool is
discarded and resubmitted once.

Executed (2026-12-10): `todo131_raises.py` reproduced each raise with
one cell; `todo131_retest.py` closed 35 error causes (`char_ngram` 18,
`cartpole` 17) — 0 error causes open (`docs/pilot/todo131/W2.md`). The
locks are `test_task_shape_refusal_lock.py` and
`test_a_dead_pool_is_not_a_cell_error.py`; the remaining opens at both
tasks are the below-bar arms (11 and 49), which the law fix owns.

## W3 — the two reopened arms (1 day)

Their geometry move clears 2 of 5 seeds, so they close only on a law
change that moves every seed — a new mechanism, screened before its
claim. W1 spent `plasticity=closed_form_ridge` and `geometry=attention`;
the next named candidate is `substrate=analog` (0.3656 on the reference
at five seeds) at `space.SCREEN_SEEDS` on the two reopened boxes, then a
claim at 5 only if every screen seed clears. The two reopened defects
are `82445bc6` and `9ba1e60f` in `results/lab/todo130/v1.sqlite3`.

## W4 — a resume, only if needed

The campaign's store is the checkpoint. A resume spends only the pending
cells, so W1–W3 never re-run an 8 h campaign to answer one screen.

## Bans

- No fixed report per question; a report is a query over the stores.
- No figure without its store, task, seeds and n.
- No claim at a screen's seeds; no screen at a claim's price.

## Definition of done

```text
W0 the example report: report.md + figures, every claim named    DONE
W1 the 8 digits arms: one named mechanism, screened at 2 seeds    DONE (0 closed, 8 refused)
W2 the error causes: fixed or quarantined                         DONE (0 of 35 open)
W3 the two reopened arms: a law change screened, claimed at 5     next
W4 a resume only if W1-W3 needs cells                            after W3
```

## Success metric

```text
claims in the report with CI, p, MDE, n : claims without one     (target 0)
figures naming store/task/seeds/n      : figures without        (target 0)
screen verdicts disagreeing with 5     : arms read at both       (target 0)
char_ngram error causes open          : fixed or quarantined     (target 0 of 35)
library boxes resolving in the freeze : unresolved              (target 0)
```
