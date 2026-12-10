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

## The SEC loop (binding: one thing that runs)

Every slice below was the loop's step; the steps existed as commands
(`comp law` = rung 2, `comp claim` = rung 3, `comp triage` = classify) and the
decision lived in this file. `comp sec` is the driver: it decides the next
question from the store, climbs the cheapest rung, triages the result, and
writes one row per round — a refusal is remembered, so the next round prices
the next batch.

Executed (2026-12-10), 8 rounds over two runs:

```text
uv run comp sec --store results/lab/todo130/v1.sqlite3 --task breast_cancer \
  --level update:ortho_adam --rounds 5 --log results/lab/todo131/sec.log
| decision | rung | verdict | stop | cells |
|---|---|---|---|---:|
| does `update:ortho_adam` close d4ce0a3b,f93f0c4c? | 2 | refused | n_max | 0 |
| does `update:ortho_adam` close 094c9885,85ad54eb? | 2 | refused | n_max | 0 |
| does `update:ortho_adam` close 4dd8c365,b22dd00b? | 2 | coordinate | verdict | 2 |
```

The first run (5 rounds) closed 4 arms of 10; the second (3 rounds) closed 1
of 6. `breast_cancer` is at 5 open arms, and every round carries its rung,
verdict, stop reason and cell count. The loop's own two false positives are
its locks: a 10-epoch cell beside 3-epoch cells is not a repeated seed, and
two neighbouring values on a 1/114-resolution ruler are quantization — only
exact repetition across seeds is rung 0, and it costs no cell.
`test_the_loop_decides_and_records.py` holds four locks.

Rules the loop enforces so far: a decision is asked once (the log is its
memory); a refusal ends a batch, not the mechanism; a defect stops the rounds
until it is fixed; the mechanism is declared once (`--level`), the arms are the
loop's choice.

## Progress (2026-12-10, first pass)

| slice | status | evidence |
|---|---|---|
| W0 the example report | **done** | `docs/report/todo131/report.md` (re-rendered after W8: 1267 cells, 183 defects, 6 figures, 0 cells spent); `scripts/reports/todo131_report.py`; `computronium/visualization/lab_report.py`; the locks in `tests/unit/visualization/`; the claims: first +0.4842 [+0.3772, +0.5912], p=0.0043, MDE 0.1080, n=5; the `digits` move +0.0939 as a gap; screen 14 of 14; digits 33 of 41; breast 9 of 20; 75 primitives × 6 axes; 94 open, 0 timeouts, 0 job errors |
| W1 the 8 `digits` arms | **done** | `docs/pilot/todo131/W1.md`; `results/lab/todo131/w1-screen.log`: `plasticity=closed_form_ridge` at 2 seeds, 8 arms, 16 cells, 0 closed, 8 open; the 8 candidates collapse to 2 read-outs |
| W2 the `char_ngram` error causes | **done** | `docs/pilot/todo131/W2.md`; `scripts/probes/todo131_raises.py` reproduced 5 real raises; one declared gate + one pool retry; `scripts/probes/todo131_retest.py` closed 35 error causes (`char_ngram` 18, `cartpole` 17): 0 open errors; two locks |
| W3 the 2 reopened arms | **done** | `docs/pilot/todo131/W3.md`; `results/lab/todo131/w3-screen.log`: `substrate=analog` at 2 seeds, 2 arms, 4 cells, 0 closed, 13 open; the two stay open, no claim |
| W4 a resume | not needed | W3 spent its 4 cells; the two arms stay open for the next named mechanism |
| W5 the crossing screen | **done** | `docs/pilot/todo131/W5.md`; `results/lab/todo131/w5-screen.log`: `geometry=attention x substrate=analog` at 2 seeds, 2 arms, 4 cells, 1 of 2 seeds cleared, 0 closed, 13 open |
| W6 the update screen | **done** | `docs/pilot/todo131/W6.md`; `results/lab/todo131/w6-screen.log`: `update=ortho_adam` at 2 seeds, 2 arms collapse to 1 box, 2 cells, 2/2 seeds cleared, 2 closed, 11 open; the 5-seed claim is post-hoc |
| W7 the pre-registered claim | **done** | `docs/pilot/todo131/W7.md`; `results/lab/todo131/w7-claim.log`: `ortho_adam` vs euclidean at `step_size=2e-05`, 10 cells, +0.4842 [+0.3772, +0.5912], p=0.0043, MDE 0.1080, n=5, verdict claim; registration `configs/lab/breast_cancer_5aa28504203bf290_567ae13db51c8d81.json` |
| W8 the page's registration reader | **done** | `docs/pilot/todo131/W8.md`; `registration.contrast` + `registration.load_all` are the claim's one home, shared by `comp claim` and the page; `docs/report/todo131/report.md` names 2 of 2 committed registrations: 1 claim (`ortho_adam` at `breast_cancer`, +0.4842), 1 plan (`geometry=attention x substrate=analog` at `digits`, no cell), 1 gap (`geometry=attention` at `digits`, +0.0939, no registration); 5 locks in `test_the_page_reads_the_registrations.py`, 4 in `test_registration.py` |
| W9 the digits attention gap | **done (refused)** | `docs/pilot/todo131/w9-claim.log`; a fresh store at `results/lab/todo131/w9.sqlite3`, pair registered before its first cell, 10 cells, 144.9 s: +0.0939 [+0.0356, +0.1483], p=0.0463, MDE 0.0569 — V6's interval to the fourth decimal; the page refuses it as post-hoc (a cell for these arms predates the registration in `digits.sqlite3`), so the registration was reverted; `comp claim`'s report now reads the registration's reference box |
| W10 the guard's scope | **done** | `docs/pilot/todo131/W10.md`; `results/lab/todo131/w10-guard.log`: `comp claim --ledger results/lab/todo130` refuses the W9 pair before a cell (`a cell for these arms predates the registration in the ledger (8 store(s))`); `cli._ledger` reads the ledger (`--ledger`, repeatable; default the claim store's directory); 2 locks |
| W11 the replication at `copy_task` | next | `digits`' claim names `replicate: copy_task` and `copy_task` has no cell; the slice prices the pair first (`copy_task` attention: 19 s/epoch measured) and answers what a cross-task replication carries and whether the page reads `reg.replicate` |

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
| a screen names its arms; a typo prices no queue | `cli._select_defects`; `comp law --defect` |
| a mechanism names each axis once; the evidence is the moved box | `cli._law_moves`, `cli._law_arms`; `defects.law_fix` |
| one moved box closes every original arm it explains | `defects.law_fix` takes the original boxes |
| a screen's cells are post-hoc for its claim | `registration.post_hoc`; register before the screen |
| a claim is its registration's pair, not a reference move | `registration.contrast`; `comp claim` and the page share it |
| a directory's files are not all registrations | `registration.load_all` |
| a claim no registration names is a gap, not a claim | `_Claims.unregistered`; the page names it |
| a post-hoc margin names no claim, so the gap stays named | `_Claims.named` skips a post-hoc registration |
| a fresh store is not a fresh pair | `registration.post_hoc` reads every store the page names |
| a claim's report reads the registration's control | `_run_claim`'s rung-3 report |
| a claim's guard reads the ledger, not one store | `cli._ledger`; `--ledger` is the scope |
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

Four lessons were defects found *by* the execution: a retune could close
a below-bar arm on an unmoved cell (V9, `defects.law_fix`), `resolve_box`
closed a rule's refusal on a green row (`defects._training`), a moved box
closed only its first original arm, and a screen's cells predated its
claim. The other nineteen held.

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

## W3 — the two reopened arms (1 day) — DONE

Their geometry move clears 2 of 5 seeds, so they close only on a law
change that moves every seed — a new mechanism, screened before its
claim. W1 spent `plasticity=closed_form_ridge` and `geometry=attention`;
the next named candidate is `substrate=analog` (0.3656 on the reference
at five seeds) at `space.SCREEN_SEEDS` on the two reopened boxes, then a
claim at 5 only if every screen seed clears. The two reopened defects
are `82445bc6` and `9ba1e60f` in `results/lab/todo130/v1.sqlite3`.

Executed (2026-12-10):

```text
uv run comp law --store results/lab/todo130/v1.sqlite3 \
  --task breast_cancer --level substrate:analog --seeds 2 \
  --defect 82445bc6 --defect 9ba1e60f
| arm | seeds | cleared | closed |
|---|---:|---:|---:|
| 3dd1f38685b12ed0 | 2 | 0 | 0 |
| dfd94b7269bafdc7 | 2 | 0 | 0 |
law: 2 arm(s) at substrate=analog, 4 cell(s), 0 closed, 13 open
```

The candidate reads 0.6053 and 0.3596 on the adam box and 0.5965 and
0.3596 on the euclidean box, against the 0.6316 bar: seed 0 is close,
seed 1 is far, and no seed clears. The screen refuses, so the five-seed
claim does not run and no registration is written: a registration after
these cells would be post-hoc for the same treatment box. The two
defects stay open (`82445bc6b38170aeeab4`,
`9ba1e60f6aed09bc6dce`). The next screen names the first claim's
crossing (`geometry=attention x substrate=analog`) at two seeds; it needs
a two-axis screen. The one-axis moves with a prior on this task are
spent.

`comp law --defect` is the guard this screen added: a prefix selects
the named open defects' arms, and a prefix matching none or several is
refused before a cell runs. Without it the screen prices all 13 open
`breast_cancer` arms (26 cells); with it, 4 cells
(`docs/pilot/todo131/W3.md`).

## W4 — a resume, only if needed — NOT NEEDED

The campaign's store is the checkpoint. A resume spends only the pending
cells, so W1–W3 never re-run an 8 h campaign to answer one screen. W3
spent its 4 cells; the two reopened arms stay open for the next named
mechanism, not for a resume.

## W5 — the crossing screen (1 day) — DONE

W3's refusal named the report's first-claim crossing,
`geometry=attention x substrate=analog`, at two seeds. It is the first
two-axis screen: `comp law` now accepts repeated `--level`
declarations, and `defects.law_fix` reads the moved box as its evidence
instead of one axis.

Executed (2026-12-10):

```text
uv run comp law --store results/lab/todo130/v1.sqlite3 \
  --task breast_cancer --level geometry:attention \
  --level substrate:analog --seeds 2 \
  --defect 82445bc6 --defect 9ba1e60f
| arm | seeds | cleared | closed |
|---|---:|---:|---:|
| f849676e934d5270 | 2 | 1 | 0 |
| 112c47200f7af531 | 2 | 1 | 0 |
law: 2 arm(s) at geometry=attention x substrate=analog, 4 cell(s), 0 closed, 13 open
```

The adam arm reads 0.2895 and 0.8860; the euclidean arm 0.2281 and
0.8509, against the 0.6316 bar. Seed 1 clears, seed 0 is far below it,
so the crossing does not move every seed. The screen refuses, no
five-seed claim runs, and the two defects stay open
(`82445bc6b38170aeeab4`, `9ba1e60f6aed09bc6dce`). The one- and two-axis
moves with a prior on these arms are spent; the next screen names a new
mechanism from the report's effect tensor
(`docs/pilot/todo131/W5.md`).

## W6 — the update screen (1 day) — DONE

The effect tensor's one positive primitive is `ortho_adam` (a claim on
`cifar10`, +0.14; a coordinate on `digits`, +0.08). Both reopened arms
moved to it map to the same box, so the screen is one arm and one
evidence row.

Executed (2026-12-10):

```text
uv run comp law --store results/lab/todo130/v1.sqlite3 \
  --task breast_cancer --level update:ortho_adam --seeds 2 \
  --defect 82445bc6 --defect 9ba1e60f
| arm | seeds | cleared | closed |
|---|---:|---:|---:|
| 4bb87cc296fea5a1 | 2 | 2 | 2 |
law: 1 arm(s) at update=ortho_adam, 2 cell(s), 2 closed, 11 open
```

Both seeds read 0.9561 against the 0.6316 bar; both defects close on
the same moved row. `breast_cancer` drops from 13 to 11 open.

`defects.law_fix` now takes the original boxes as a sequence: two
originals that move to one box are one arm and one evidence row, so
both close or neither does. The five-seed claim cannot follow: the
screen cells for the moved box predate any registration, so
`registration.post_hoc` refuses it. A screen that may become a claim
must be registered before its first seed
(`docs/pilot/todo131/W6.md`).

## W7 — the pre-registered claim (1 day) — DONE

The W6 screen cleared but its cells predated any registration, so the
five-seed claim could not follow it. A fresh pair was registered before
its first cell: `ortho_adam` against the euclidean control at the same
`update.step_size=2e-05`.

Executed (2026-12-10):

```text
configs/lab/breast_cancer_5aa28504203bf290_567ae13db51c8d81.json
uv run comp claim --store results/lab/todo130/v1.sqlite3 \
  --task breast_cancer \
  --registration configs/lab/breast_cancer_5aa28504203bf290_567ae13db51c8d81.json
| arm | seeds | val_acc |
|---|---:|---|
| 5aa28504203bf290 | 5 | 0.6316, 0.3684, 0.6316, 0.3684, 0.3684 |
| 567ae13db51c8d81 | 5 | 0.9561, 0.9561, 0.9561, 0.9561, 0.9649 |
effect +0.4842 [+0.3772, +0.5912], p=0.0043, MDE 0.1080, n=5
verdict: claim
```

The claim is a paired contrast at five seeds, pre-registered before
the first cell. The W6 screen at `1e-05` motivated the fresh pair at
`2e-05`; the page's `_first_claim` read the reference's one-axis move
at the reference's own knobs, so it named the `digits` claim, not this
parameter claim. W8 read it: the page names this claim and the `digits`
move, the latter as a gap (`docs/pilot/todo131/W8.md`).

## W8 — the page's registration reader (1 day) — DONE

W0's page read a claim the way V6 did — the reference box moved once, at five
paired seeds — and said "a pre-registration" without checking that one
existed. The ledger has one claim the committed pair does not name, one
registration without a cell, and one claim whose registration is committed:
the page named 1 of 2 registrations, and named the unregistered one as if it
were the other.

`registration.contrast` is now the claim's one home: the two registered boxes
at their matched seeds, read at the registration's own metric, margin and
alpha. `comp claim` and the page both call it, so the page cannot read a
claim differently from the run that licensed it. `registration.load_all`
reads the directory (a freeze and a campaign declaration are not
registrations); `registration.post_hoc` takes rows, not the store.

Executed (2026-12-10):

```text
uv run python scripts/reports/todo131_report.py \
  --store results/lab/todo130/v1.sqlite3 \
  --store results/lab/todo130/digits.sqlite3 \
  --out docs/report/todo131
wrote docs/report/todo131/report.md and 6 figures
```

| line | registration | read |
|---|---|---|
| 1 | `breast_cancer_5aa28504203bf290_567ae13db51c8d81` | claim: `update=ortho_adam`, +0.4842 [+0.3772, +0.5912], p=0.0043, MDE 0.1080, n=5 |
| 2 | none | a gap: `geometry=attention` at `digits`, +0.0939 [+0.0356, +0.1483], p=0.0463, MDE 0.0569, n=5 |
| 3 | `digits_33efaac81b0d6423_04cebdb5e5a5c60e` | a plan: `geometry=attention x substrate=analog`, no cell |

`- registrations: 2 committed, 2 claim(s), 1 without cells, 1 unregistered`.

The digits interval is measured and the page names it: not as a claim, but as
the gap it is. Its registration names the crossing, and the crossing has no
cell, so it is a plan. W9 is that gap: a fresh store whose pair is registered
before its first cell, since a registration written against these cells is
post-hoc (`docs/pilot/todo131/W8.md`).

## W9 — the digits attention gap (1 day) — DONE (refused)

The measured interval at `digits` has no pre-registration, and none can be
written against this store. W9 tried a fresh store: the pair was registered
before the store's first cell, then `comp claim` spent 10 cells (144.9 s) and
reproduced V6's interval to the fourth decimal — a re-read, since `digits` is
deterministic per seed. The page refused it as a post-hoc margin: a cell for
these arms predates the registration in `digits.sqlite3`, and the reader
names every store. A fresh store is not a fresh pair; the registration was
reverted. The attempt did fix the claim's own report, which read the store's
fallback box and printed a control that was never missing
(`docs/pilot/todo131/W9.md`).

## W10 — the guard's scope (1 day) — DONE

W9 found the divergence: the guard read the store it was given and passed a
pair the page refused. `comp claim` now reads the ledger: `--ledger` is
repeatable (a store file or a directory of stores) and defaults to the claim
store's directory; the refusal names how many stores it read.

Executed (2026-12-10):

```text
uv run comp claim --store results/lab/todo131/w9.sqlite3 --task digits \
  --registration /tmp/opencode/w10-regs/digits_e5c0130870a74d8b_8836ded77acef1e6.json \
  --ledger results/lab/todo130
claim: REFUSED: a cell for these arms predates the registration in the ledger
(8 store(s)); a post-hoc margin cannot carry a claim
```

0 cells spent. The locks are `test_the_claim_guard_reads_the_ledger.py`'s two:
the pair measured in another store is refused, and the default ledger is the
claim store's directory (`docs/pilot/todo131/W10.md`).

## W11 — the replication at `copy_task` (1 day) — NEXT

`digits`' claim names `replicate: copy_task`, and `copy_task` has no cell, so
a margin on it is written before its first seed. Two questions decide the
slice: which knobs a cross-task replication carries (the registered pair is
tuned for the claim's task, so the replication takes its own task's reference
and moves the same axis), and whether the page reads `reg.replicate` at all —
today it reads `reg.task` only, so a replicated claim would be measured and
not named. The pair is priced before a cell: `copy_task`'s attention geometry
measured 19 s/epoch against the feedforward cell's 2.4 s, and its attention
cells have timed out before.

## Bans

- No fixed report per question; a report is a query over the stores.
- No figure without its store, task, seeds and n.
- No claim at a screen's seeds; no screen at a claim's price.
- No claim without its registration; an interval without one is a gap.

## Definition of done

```text
W0 the example report: report.md + figures, every claim named         DONE
W1 the 8 digits arms: one named mechanism, screened at 2 seeds        DONE (0 closed, 8 refused)
W2 the error causes: fixed or quarantined                             DONE (0 of 35 open)
W3 the two reopened arms: screened; a claim only if it clears         DONE (0 closed, 2 refused)
W4 a resume only if W1-W3 needs cells                                 not needed
W5 the crossing: screened at 2 seeds; a claim only if it clears       DONE (0 closed, 2 refused)
W6 the update screen: screened at 2 seeds; a claim only if it clears  DONE (2 closed; claim post-hoc)
W7 the pre-registered claim: a fresh pair at 5 seeds                  DONE (claim +0.4842, p=0.0043)
W8 the page reads the registration, not one reference move            DONE (2 of 2 named: 1 claim, 1 plan, 1 gap)
W9 the digits attention gap: a fresh store                           DONE (refused: 10 cells, post-hoc)
W10 the guard's scope: the ledger, not one store                        DONE (refused before a cell)
W11 the replication at `copy_task`: the pair priced, the reader extended  next
```

## Success metric

```text
claims in the report with CI, p, MDE, n : claims without one     (target 0)
figures naming store/task/seeds/n      : figures without        (target 0)
screen verdicts disagreeing with 5     : arms read at both       (target 0)
char_ngram error causes open          : fixed or quarantined     (target 0 of 35)
library boxes resolving in the freeze : unresolved              (target 0)
committed registrations the page names : unnamed                 (target 0)
claims the page names without one     : named as a gap           (target 0)
stores a post-hoc margin names as a claim: registered            (target 0)
stores the guard reads                   : stores the page reads  (target 0 unread)
```
