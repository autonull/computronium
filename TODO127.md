# TODO127 — The round: batch the work, publish one page, repeat

**The single source of truth for development.** Supersedes `TODO126.md` (now a
stub; its measurements and its open rows are merged below). `TODO124.md` holds
what the lab was built from and why. `TODO128.md` is the simplification plan:
it deletes the duplicates this plan's defects kept finding (D18, I2, I15, I17),
and its rounds run *beside* this queue — a `refactor:` commit is not a page, so
it never displaces a Class I/II batch. Its R0 is this plan's own next batch: an
instrument failure is a type, not a broken primitive (today's 37 of 43 `error`
rows in the 3-task matrix were CUBLAS/OOM at 3 workers).

## The loop, stated once

The loop turns a **round**, not an item. A round is one batch of measurement
and one batch of fixes, **planned before it spends**, closed with **one page**.
The page is the product: a claim with its numbers and its row citations, or a
map row with its reason. The object under study is unchanged: the six-axis
space, and the deliverable is the atlas plus the registered claims.

The round's first job is the **defect queue**: coverage grows it (a new task
surfaces its own failures), class batches finish it — a row closes by a fix
with a lock or by refutation with a named cause, not by becoming healthy.
Discoveries are a byproduct, not a workstream: `patterns`/`propose` output is
read at close and competes for the next batch under the existing priorities,
behind Class I/II defects and pages in hand. No discovery step, quota or
ledger is added; a suggestion that matters surfaces the way `attention` did —
a refusal naming the missing cells, measured next.

Why a round and not the next item: the last three sessions each spent a session
on one defect, and two of them (D20, 2f) were found by the same call. A batch
of one class is one lock, one verification and one commit set. Item-by-item is
what made the iteration granularity too fine.

## Where the loop stands (measured 2026-12-08)

| | state |
|---|---|
| machine steps | `sweep`, `queue`, `health --check`, `record`, `propose`, `claim` exist and are locked; `round --plan/--run/--close` exist and are locked (round 2); `node --serve` serves one machine's lab over HTTP and is locked (round 3c); `publish` does not exist yet, so pages are the round's close |
| declarations | one primary knob per axis, read from the schema (`lab/knobs.py`); no range table in the lab, and one union (`harvest_schema`) |
| digits atlas | **439 cells, 67 rows: 40 healthy / 12 below bar / 10 illegal / 5 error** — stored before the refusal had a type, so a re-read classifies by type (7 of the store's 15 `error` cells are refusals) |
| update axis | **17/17 healthy**: `ortho_adam` 0.986, `adam` 0.953, `muon` 0.925, `cascade_synapse` 0.564 |
| credit axis | 2 healthy (`local_contrastive` 0.528, `pepita` 0.767), 11 below bar |
| lab locks | 127 tests (128 with the deferred-imports lock); `tests/primitives` 128 passed, 132 skipped (round 1's count) |
| defects | 21 recorded, 17 closed; D19's refusal closed (I9, round 3b page below); D21 re-scoped to I10 (I7 page below) |
| defect queue | digits alone: 17 work items (`comp queue`); the P3 sweep grows it to three tasks, then round 4 finishes it by class — queue completion outranks discovery |
| health floor | `configs/lab/health_baseline.json`: 67 rows, 10 refusals, written alone |
| batch cost | a laddered pass: **68 cells in 25 min** at 3 workers; a full re-read: 0 cells in 6 min |
| three-task atlas | sweep126: **205 rows** — digits 40/12/10/5, copy_task 26/13/9/19, breast_cancer 32/7/9/19, xor 4 update; **37 of 43 `error` rows carry a GPU-memory cell** (P3 recorded, TODO128 R0 owns the class) |
| publishable now | **three pages in hand** (P0); P2's two-task numbers measured; P1 claimed on copy_task (gate `replicated`), coordinate on digits (round 2 page) |

## Round 1 (closed 2026-12-08): the integrity batch

The page: five rows closed, four by a lock and one by an artifact, and two
instrument rows left open.

| # | verdict | the row it cites | the number it carries |
|---|---|---|---|
| **I1** | a refusal is a type | `StructuralVoidError`; `_compose_cell` catches it, `SystemConfig.validate` and the geometry builders raise it | D17's 7 of 15 `error` rows are refusals; a typo stays an `error` row, which is work |
| **I2** | one declaration per knob | `test_one_declaration_lock`: a range outside `hyperparameters()`, a split on a primitive name, a second union | the second union (`acceleration.coordinate.sweep_hyperparameters`) deleted; 3 scans fail on a planted module |
| **I3** | the baseline is a floor | `configs/lab/health_baseline.json` + `test_the_committed_baseline_is_a_floor` | 67 rows, 10 refusals; `health --check` names no regression |
| **I4** | the matrix is the store's | `health.matrix`, `test_slice_does_not_shrink_the_matrix` | 67 rows over six axes, one task; a six-axis store writes six axes from a one-axis run |
| **I5** | a refusal names the cause | `propose._cause`, `test_a_refusal_names_its_cause` | `copy_task: no paired treatment against its reference` reaches `comp propose` |
| **I7, I9** | open | D21's crash; D19's refusal half (the clamp landed, the classification is round 3's) | — |

Four commits: the type, the lock + the write, the baseline alone, and this
page. The baseline could not ride with the fix (a floor moved under the batch
it verifies), and the page is not a fix.

**What round 1 did not walk.** The 67-row `health.json` was already the
store's matrix (checked against `sweep126.sqlite3`: the same 67 keys, the
same values), so no `--axis` run re-wrote it; the lock plants a one-axis
slice over a six-axis store instead. A measured `--axis` run of the credit
ladder is round 4's first cell, not this round's.

**What proved each lock.** Every scan was planted once and watched to fail:
a range outside `hyperparameters()`, a split inside one, a second union, a
one-axis slice written over a six-axis store, and a refusal that repeats the
verdict instead of the cause. A lock that passes today is not proven; it is
proven by the defect it rejects.

## Round 2 (partially closed 2026-12-08): the publish instrument

The page: the three `round` commands exist and are locked, I6's reference
cells landed so copy_task pools, the attention cells were re-measured at
their pilot watchdog, and the preregistered claim ran: `claim` on the
replicate, `coordinate` on the primary (rows **ATTN**/**P1** below).

| # | verdict | the row it cites | the number it carries |
|---|---|---|---|
| **R1** | a declaration before the spend, or a refusal | `lab/round.py:plan`, `cli._illegal_boxes` (the compose probe) | planted: no baseline, an unpriced legal box, an unnamed done-when each refuse and write nothing; the probe names `diffusion` refused and the default box legal |
| **R2** | only the missing cells, budget between jobs | `lab/round.py:run` (`_sweep_rows`, never refreshed) | a second run lands 0 new keys; `budget_cells=1` stops the lane with the second task named remaining |
| **R3** | one page, exactly one next batch | `lab/round.py:close_page/next_batch` | a planted second next-batch section fails the lock; the real close (xor × plasticity, tmp store) declared 6 cells, measured 5 new, and named `conflict_adaptive`'s measure batch next |
| **I6** | one reference per task, measured | `propose` per-task `references`; 5 cells `33efa…` on copy_task (L1, 10 epochs) | copy reference 0.2085/0.1915/0.1535/0.1655/0.1890 (mean 0.1816; its tuned 0.0032 box reads 0.2402); ridge pools task-dependent (+0.0250 digits / −0.0221 copy, I²=0.75); the attention refusal names copy_task's 5 timeout rows |
| **ATTN** | copy_task attention re-measured at its pilot watchdog | 5 cells `ba9298…` (948 s watchdog, was fixed 150 s) | 0.2755/0.3140/0.2605/0.2620/0.2765, all ok; against the 0.1 control the pooled pattern reads task-dependent (+0.0961 copy, I²=0.86 — step-confounded), against each task's own tuned reference **consistent** (+0.0444 digits / +0.0375 copy, pooled +0.0395, I²=0.00) |
| **P1** | the claim ran: replicated on copy, coordinate on digits | registration `configs/lab/digits_33efaac81b0d6423_04cebdb5e5a5c60e.json` (committed before its seeds), fresh claim store, n=5 paired | copy_task: +0.0531, CI [0.0183, 0.0879], p=0.012 → **claim**, gate `replicated`; digits: +0.0361, CI [0.0044, 0.0644], p=0.122 → **coordinate** (CI does not clear the 0.01 margin). The claim is established on the replicate, not the primary |

Two commits: the instrument batch (`feat:` round commands + I6 code,
with their locks) and this page. The 5 I6 cells and the verification
round's cells are scratch-store rows, not commits.

**What round 2 did not do.** The digits arm did not claim (coordinate,
above). The declared batch is the
sweep's own walk (`_sweep_rows` ignores `--limit`): the first
verification round declared a limit-1 slice, timed out mid-walk at 43
rows, and resumed by construction — the declaration now walks the full
matrix it prices. The claim spend itself ran afterwards: attention cells
re-measured, registration committed before its seeds, both arms measured
in a fresh store (the campaign store's predating rows would trip `post_hoc`).

**What proved each lock.** Planted once and watched to fail: the
baseline check disabled (R1 refusal test fails), `refresh=True` in the
run lane (R2's call log fails), a second next-batch section (R3's count
fails), and `propose` reading the shared default reference for every
task (I6's test fails). All restored; no plant remains.

## Round 3a (partially closed 2026-12-08): past tolerance is a timeout, not a crash

The page: I7's premise did not survive measurement, and its classification
gap is fixed and locked. `lazy` at tolerance 1e-6 is not lethal: the
settle exhausts its 30 steps at every ladder tolerance on digits (the
protocol's normal termination), in ordinary time and memory. The recorded
worker died by SIGKILL a fifth of the way into its budget under
shared-machine load — I10's mechanism, not the settle's.

| # | verdict | the row it cites | the number it carries |
|---|---|---|---|
| **I7** | past tolerance reads `timeout`; inside budget stays `crash` | `lab/pool.py:_expired_row`; `scripts/probes/lazy_tolerance.py` | digits/L0, 10 epochs: 1e-4 → ok 105.5 s, 1772 MB; 1e-6 → ok 108.8 s, 1794 MB; both 30/30 steps, converged=0; the exact ladder batch through the pool: all ok in 283 s; the recorded crash died ~121 s of its 577 s budget |

**What proved the lock.** The elapsed branch disabled (`if False:`), the
past-budget test fails; restored, 3 passed. The integration half — a
never-converging lazy settle (tolerance 1e-12) under a 1 s watchdog —
reads `timeout` through the real pool.

**What round 3a did not do.** No sweep ran, and I9 is untouched:
the next batch is round 2's remaining spend (copy_task's 5 attention
cells at their pilot watchdog → `propose` → `claim`), ahead of round 3's
I9 + three-task sweep by the plan's own order.

Two commits: the classification fix with its lock and probe, and this page.

## Round 3b (closed 2026-12-08): an out-of-domain point is illegal at compose

The page: I9 closed. A `sparse` box naming `substrate.sparsity` outside the
declared domain is refused by `SystemConfig.validate` before any training,
so the cell and the round's compose probe both read it `illegal` — where
the stored ladder points at 5.0 and 50.0 read `runtime_error` inside
GradientCredit (every weight pruned, no gradient reached the targets).

| # | verdict | the row it cites | the number it carries |
|---|---|---|---|
| **I9** | out-of-domain sparsity refuses at compose | `SPARSITY_DOMAIN` in `ontology/substrate/_substrate.py`, read by `hyperparameters()` (the ladder) and by `system._validate_sparse_substrate_update` (the refusal); lock `test_an_out_of_domain_point_is_illegal_at_compose.py`; probe `scripts/probes/sparsity_out_of_domain.py` | stored cells (sweep126): 5.0/50.0 → `error`, cause `runtime_error`. Now: validate refuses 5.0/50.0/−0.5/1.0 and passes 0.0/0.5/0.99; `run_cell` (digits, sparsity 5.0) → `status=error, cause=illegal`, no training |

**What proved the lock.** Written against the unfixed tree first (5 failed,
3 passed), then planted once more with the refusal branch disabled
(`if False:`): the same 5 fail; restored, 8 passed. The first
implementation read `hyperparameters()` inside `validate` and I2's
one-declaration lock refused it as a second union — the domain moved to
the `SPARSITY_DOMAIN` constant both readers share, and the lock passes
unmodified.

**What round 3b did not do.** No sweep ran, and the stored rows are
history: sweep126's two `runtime_error` rows stay as recorded (health
reads `sparse`'s best point, already healthy at 0.9167; the clamp already
keeps new ladders ≤ 0.99, and a box naming 5.0 directly now lands
`illegal` instead of training). **The next batch is round 3's remainder:
the three-task sweep** — `comp sweep --tasks copy_task,breast_cancer`
(unattended, 3–8 h) → **P3** — ahead of round 4 (I8). I15 (the reference
record belongs to the store) queues before the next pooling/`claim`
round, not before this sweep's cells.

Two commits: the refusal with its lock and probe, and this page.

## Round 3c (instrument, 2026-12-08): a node is served and directed over HTTP

The page: the lab can now be split across machines without a scheduler and
without a shared database. `comp node --serve` wraps the existing CLI; a
typed job becomes one `comp` argv in its own process group, so the store's
key-resumability is the whole recovery story.

| transport | verdict |
|---|---|
| HTTP | **the transport of record** (FastAPI/uvicorn, already declared for deployment serving). Jobs run for hours and artifacts are files: `curl` debugs, and a job's lifecycle is an HTTP resource, not a tool call |
| MCP | **an optional adapter** (`lab/node_mcp.py`), same service functions, activated only when `mcp` is installed. Nothing in the repo used MCP before this round; it is for agents, not for the wire |
| gRPC/DHT (`p2p/`) | not reused: that is tile-mesh tensor transport, not node control |

What a node answers: `GET /v1/health` (host, cpus, disk, calibration,
active job, store census by task × status), `POST /v1/jobs` (202; **409**
while one runs; **422** on a bad kind or a round without a budget),
`GET /v1/jobs/{id}` (record + log tail), `POST /v1/jobs/{id}/cancel`,
`POST /v1/calibrate` (one pilot, writes this host's factor — pilots belong
to the machine that paid them), `GET /v1/artifacts/{store|pilot|report|health}`
(the store through SQLite's backup API, so a snapshot never tears a WAL).

**Guardrails are the design.** The argv is built server-side from validated
fields (registered tasks, bounded ints, a mandatory round budget) and never
from a caller's string; the token is compared in constant time and absent
means 503; one job per node; kill is `SIGTERM` to the process group with a
`SIGKILL` after 10 s. Records live on disk: a record still `running` at
startup is finalized `interrupted` **and its process group is killed** — a
restarted node does not inherit a worker.

**The coordinator adds no daemon.** `assign_tasks` balances predicted
minutes (pilot walltimes) by each host's calibration factor, longest task
first; `coordinate` posts, waits, pulls each shard's store and merges by
cell key. Merge semantics are the point: same key and same verdict is a
skipped duplicate, same key with a **different** verdict is a counted,
named conflict — never overwritten, because two hosts disagreeing about one
declaration is a defect, not a tie to break silently.

**What this round did not do.** No scheduler, queue, or priority: a batch
is still declared by `round --plan`, and the node only runs what it is
told. The wide round still waits on round 4. And one gap is now recorded
as **I16**: the store does not say which host measured a cell, so a merged
atlas cannot audit cross-host comparability (device class, thread count)
after the fact — the merge detects verdict conflicts but cannot name why.

Two commits: the node with its locks, and this page.

## The round (R1–R3)

One round = one plan, one run, one close. Three commands, in this order.

### R1 — `comp round --plan`: the batch is declared before it spends

```bash
uv run comp round --lane measure --tasks digits,copy_task --budget-minutes 90
uv run comp round --lane fix --class III --budget-minutes 45
```

- Reads `comp queue --json`, the atlas gaps and the publish queue, then prints
  the batch: each job, the cells it measures (or the defects it closes), its
  price from `pilot.json`, and the budget it spends.
- **Refuses to plan** without a baseline, without a priced pilot for every box
  in the batch, and without a job whose "done when" it can name.
- A plan is a **declaration**: it is written to `results/lab/round.md` before
  the first cell, so a stopped round still names what it intended.
- **Lock**: `test_a_round_declares_its_batch_before_it_spends`.

### R2 — `comp round --run`: the batch measures only what is missing

- The measure lane calls `_sweep_rows` at the batch's boxes; the store's keys
  make it resumable, so a stopped round resumes and a re-read measures nothing.
- The fix lane runs the class's lock and its verification, one class only.
- **Budget** stops the lane, not the round: a lane that hits `--budget-minutes`
  or `--budget-cells` closes with what it measured and names the rest.
- **Lock**: `test_a_round_measures_only_the_missing_cells`.

### R3 — `comp round --close`: one page and one next batch

```bash
uv run comp round --close        # writes results/lab/round.md, prints the next batch
uv run comp publish --atlas      # one map page: numbers, boxes, reasons
uv run comp publish --claim C1    # one claim page: numbers, CI, p, I^2, rows
```

- The close writes the page: the cells measured, the verdicts that moved, the
  defects closed, the row each number cites, and **the next batch**. The close
  also reads `patterns`/`propose` over the store; a suggestion is eligible as
  the next batch only at its existing priority rank (behind Class I/II and
  pages in hand) — it is an ordinary box for the measure lane, not a new
  batch type.
- **Lock**: `test_a_round_closes_with_one_next_batch`.
- Two commits per round at most: one `fix:` for the batch, one `docs:` for the
  page. A round that needs a third commit was two rounds.

## Batching rules (the granularity)

| rule | why it is a batch |
|---|---|
| **one class per fix batch** | one lock covers the class, and the verification is one command |
| **one task × all six axes per measure batch** | each axis pass re-prices the pilots; a matrix pass pays them once (68 cells / 25 min) |
| **seeds together, never seed by seed** | a seed is a replicate, not a batch: 5 seeds in one pool pass |
| **≤ 3 defects or ≤ 200 cells or ≤ 90 min** | the round's budget; a bigger batch is two rounds |
| **never fix in-flight** | a batch that finds more than 2 Class I/II defects stops and records them |
| **publish before instrument when a page is in hand** | a page is the product; an instrument is a means |

Priorities inside a batch, highest first: a **Class I** defect (a number changed
or a worker died) → a **page in hand** (P0) → a **Class II** defect (a verdict
that cannot be audited) → a measure batch that unblocks a claim → a Class
III/IV defect. A `propose` suggestion enters only at the fourth rank: it never
displaces an open Class I/II item, so growing and finishing the queue is what
improves the results — fixing laws and declarations, not hunting patterns.

## The publish queue

A claim is publishable only with: **5 paired seeds**, a CI that excludes 0 at
the declared alpha, a **clean control** (`report.reference_clean`), a
pre-registered `Registration`, and a replicate on a second task family. A
single-task pattern is publishable as a **scope statement**, never as a claim.

| # | page | what it says | needs | state |
|---|---|---|---|---|
| **P0a** | the digits atlas | 67 rows, 40 healthy / 12 below / 10 illegal / 5 error, one reason per row | `comp publish --atlas` | **in hand** |
| **P0b** | a step belongs to its rule | update axis **7/18 → 17/18** once each rule carries its declared step | `comp publish --atlas --axis update` + `comp record` lines | **in hand** |
| **P0c** | a refusal is not a defect | 10 of 15 errors are refusals; the queue **27 → 17** work items | `comp queue --class` | **in hand** |
| **P1** | `attention × substrate` replicates | pattern pooled +0.0395, I²=0.00 (digits +0.0444 / copy +0.0375, each vs its own tuned reference); preregistered claim: copy_task +0.0531 CI [0.0183, 0.0879] p=0.012 **claim**, digits +0.0361 CI [0.0044, 0.0644] p=0.122 **coordinate** | a digits claim would need a new registration at larger n (a named decision, not a rerun of this one) | replicated gate on copy_task; primary arm coordinate |
| **P2** | `closed_form_ridge` is task-dependent | +0.0250 digits / −0.0221 copy_task, pooled −0.0097, I²=0.75 (measured 2026-12-08, two tasks; the plan's third-task +0.0123 was TODO126's) | a two-task scope statement page; a claim is refused by design (the verdict is task-dependent) | numbers in hand |
| **P3** | the three-task atlas | 6 axes × 73 primitives × 3 tasks; the coverage claim with its illegal rows classified | `comp sweep --tasks copy_task,breast_cancer` (3–8 h, unattended) | next batch: round 3's remaining spend (I7, I9 landed) |
| **P4** | the credit axis's working knob | `credit_norm` and `readout_error` move a credit rule where `feedback_scale` moves none | a categorical ladder (I8) | after I8 |

## The integrity queue

| # | class | item | size | blocks |
|---|---|---|---|---|
| — | — | **round 1 closed I1–I5** (page above); the queue keeps only what is open | — | — |
| — | — | **I6 closed 2026-12-08** (round 2 page): `propose` reads each task's own reference; copy_task's reference at 0.1 measured (5 cells, mean 0.1816), then restored to its tuned 0.0032 box (mean 0.2402) once the 0.1 pairing showed step-confounded — treatments now pair against their own tuned reference; the record that lost that box is I15) | — | — |
| — | — | **I7 closed-re-scoped 2026-12-08** (round 3a page): the settle already bounds its steps (protocol rule 1; 30/30 at 1e-4 and 1e-6 alike, ~110 s and 1.8 GB); the recorded death was an external SIGKILL at ~121 s of 577 s — the memory mechanism is I10. Landed here: a worker lost past its budget reads `timeout` | — | — |
| — | — | **I9 closed 2026-12-08** (round 3b page): an out-of-domain `sparsity` is `illegal` at compose — `SystemConfig.validate` refuses outside `SPARSITY_DOMAIN` (0.0, 0.99), the same tuple `hyperparameters()` declares; the stored 5.0/50.0 `runtime_error` rows are D19's evidence and stay in the store as history | — | — |
| **I8** | IV | **a categorical ladder**: `Knob` carries members, `_points` walks them, `credit_norm` and `readout_error` are laddered | M | P4, the 11 credit rows |
| **I10** | V | **crashes under load**: measure peak RSS once per primitive into `pilot.json`, and `Pool` refuses a worker count whose measured sum cannot fit | S (was L) | unattended wide rounds |
| **I11** | V | **`delayed_cue` reproduces as a readable `crash` row** (old R10) | M | I10's reproducer |
| **I12** | — | **A3**: adopt `statsmodels.combine_effects`, verify against the hand-rolled pooling on the stored rows, then delete the latter | decision + S | the reference pooling |
| **I13** | — | **A4** store decision (SQLite log + DuckDB export, or move) | decision | — |
| **I14** | — | **`evidence/`**: state the role in the plan (keep it: `validation/preregistration.py` reads its `DEFAULT_MIN_SEEDS`) | text | — |
| **I16** | III | **a cell does not name the host that measured it**: a merged multi-host atlas cannot audit comparability (device class, threads, calibration) after the fact, and a verdict conflict cannot name its cause — record the measuring host on the row | M | every multi-host claim |
| **I15** | III | **the reference record belongs to the store**: `results/lab/reference.json` is one shared scratch file every store in the directory reads, and it lost copy_task's tuned entry (the 0.0032 box its cells were measured against) — a per-store reference file, or a reference derived from the store's own rows | M | every future pooling; round 4, before any claim relies on it |

**Locks this queue adds**, each failing on the next one:

```bash
uv run pytest tests/unit/lab/test_a_settle_past_its_tolerance_times_out.py  # I7
uv run pytest tests/unit/lab/test_an_out_of_domain_point_is_illegal_at_compose.py  # I9
uv run pytest tests/unit/lab/test_a_round_declares_its_batch.py  # R1
uv run pytest tests/unit/lab/test_a_round_measures_only_the_missing_cells.py  # R2
uv run pytest tests/unit/lab/test_a_round_closes_with_one_next_batch.py  # R3
uv run pytest tests/unit/lab/test_a_node_serves_status_and_jobs.py  # node: token, 409, cancel, merge, SIGTERM
```

## Ordered work (rounds, in dependency order)

| round | batch | why here | done when |
|---|---|---|---|
| **1** | **closed 2026-12-08**: the integrity batch, I1–I5 (the type, the lock + the write, the baseline alone, the page) | every later number is read through these three verdicts; I3 must be its own commit (never beside a fix) | `illegal` is a type; the one-declaration lock fails on a duplicated range; `health --check` has a baseline; `health.json` holds 67 rows after an `--axis` run |
| **2** | **publish batch**: the three `round` commands (written before the spend), then I6 (5 cells) → `propose` → `claim` → **P1** and **P2** pages | two pages are in hand when 5 cells land; no instrument work in the batch | `comp claim` prints `replicated` on both tasks; the two pages cite their rows. **Status 2026-12-08: commands + I6 + attention cells + claim landed (round 2 page); copy_task claimed with gate `replicated`, digits read `coordinate` — P1's primary arm remains open by decision, not by spend** |
| **3** | **scope batch**: I7, I9, then `comp sweep --tasks copy_task,breast_cancer` (unattended, 3–8 h) | the atlas is the coverage claim; a crash-free pass is a precondition | `health.json` covers 3 tasks and 6 axes; the round's page is **P3**. **Status 2026-12-08: I7 landed re-scoped (round 3a page), I9 landed (round 3b page), round 2's attention cells → `claim` spent (P1 page); remaining is only the sweep (unattended, 3–8 h → P3). I15 queues before the next pooling/`claim` round, not before this sweep's cells. **Sweep launched 2026-12-08 (unattended, resumable by store keys): `uv run comp sweep --tasks copy_task,breast_cancer --seeds 1 --workers 3 --threads 2 --store results/lab/sweep126.sqlite3`; P3 page is written at its close, from the store's matrix. Measured mid-flight 2026-12-08: copy_task pilots exceed the 300 s bootstrap cap under 3-worker load, so their cells run at the 600 s fallback watchdog — slower, and the honest cap; the pass continues (I10's territory)** |
| **4** | **queue batch**: triage the enlarged queue (`comp queue` over the 3-task store), close Class I/II mechanisms by class batch, land I15, then the categorical batch (I8) and a credit claim | the sweep grows the queue to three tasks; finishing it — by fix-with-lock or refutation-with-cause — outranks new measurement, and the credit axis is the largest below-bar cluster (11 rows) behind a knob that moved 0 verdicts | no Class I/II item left without a named batch; I15 landed (references are per-store); I8 landed and the credit rows re-read — one rule above the bar at `credit_norm` or refuted with a named mechanism — and a claim over two tasks if one clears |
| **5** | **cost batch**: I10, I11, then a wide unattended round (6 axes × 3 tasks × 5 seeds) | only when a timeout or a crash is measured; the peak is priced per primitive; the wide round runs only once round 4's Class I/II items are closed | a wide round completes with no `crash` row and no inflated watchdog |
| **6** | **decisions**: I12, I13, I14 | they close the plan's own open decisions; none changes a number | one named choice per decision, with its row |

## Rules enforced in code

| rule | where | test |
|---|---|---|
| cheapest falsifier first (rungs 0–2 before 3) | `rungs.py`, `cli.py` | `test_rungs.py` |
| a low cell is a defect with a named mechanism | `triage.py` | `test_triage.py` |
| a defect needs a probe and a failing test | `defects.py` | `test_defects.py` |
| a registration is committed before the first seed | `registration.py` | `test_registration.py` |
| a post-hoc margin cannot claim | `registration.post_hoc` | `test_registration.py` |
| a claim needs five paired seeds + CI + p < alpha | `stats.py` | `test_stats.py` |
| a negative needs `mde <= margin` | `stats.py` | `test_stats.py` |
| the ruler belongs to the task | `cell._ruler`, `report.py` | `test_ruler.py` |
| every cell records its box, ruler and heartbeat | `cell.py`, `store.py` | `test_store.py` |
| a watchdog is 2× a pilot measured at the run's size | `pilot.py`, `cli._price` | `test_pilot.py` |
| the raw data is always analyzable | `report.py` | `test_report.py` |
| an unclean control claims nothing | `report.reference_clean` | `test_report.py` |
| a cell must learn its task at a workable box | `cell.run_cell` | `test_learning_lock.py` |
| a task declares its learning floor | `task_registry`, `cli._star_epochs` | `test_config.py` |
| an arm carries its own declared step | `space.arm` | `test_health.py` |
| health reads a primitive's best point | `health.health` | `test_health.py` |
| a declaration is the run (no silent drops) | `config.LabConfig` | `test_config.py` |
| a slice restricts one axis, keeps the rest | `cli._levels` | `test_patterns.py` |
| a pattern is pooled, with its heterogeneity | `patterns.pool` | `test_patterns.py` |
| breadth: the thinnest task leads | `breadth.py` | `test_end_to_end.py` |
| every declared package imports | `tests/property` | `test_declared_packages_import.py` |
| a sweep resumes from the store | `store.pending` | `test_sweep.py` |
| a failed pilot is a row, not an abort | `cli._price` | `test_pilot_fallback.py` |
| a price belongs to a box, not a task | `pilot.load` | `test_pilot_fallback.py` |
| a regressed primitive fails the check | `health.check` | `test_health_baseline.py` |
| a broken primitive becomes an open defect | `queue.record_defects` | `test_queue.py` |
| a recorded sentence cites a stored row | `record.measure` | `test_record.py` |
| a proposal names two axes and a second task | `propose.propose` | `test_propose.py` |
| a claim names `replicated` / `single-task` | `registration.gate` | `test_replication.py` |
| a watchdog charges the run's box and worker count | `pilot.Price.watchdog_for`, `cli._timeout` | `test_watchdog_shape.py` |
| a round declares its batch before it spends, or refuses and writes nothing | `round.plan`, `cli._illegal_boxes` | `test_a_round_declares_its_batch.py` |
| a round measures only the missing cells; a budget stops the lane between jobs | `round.run` | `test_a_round_measures_only_the_missing_cells.py` |
| a round closes with one page and exactly one next batch | `round.close_page`, `round.next_batch` | `test_a_round_closes_with_one_next_batch.py` |
| a proposal reads each task's own reference control | `propose.propose(references=)` | `test_propose.py` |
| a worker lost past its budget reads `timeout`, inside it `crash` | `pool._expired_row` | `test_a_settle_past_its_tolerance_times_out.py` |
| an out-of-domain sparsity is `illegal` at compose, not a training error | `system._validate_sparse_substrate_update`, `SPARSITY_DOMAIN` | `test_an_out_of_domain_point_is_illegal_at_compose.py` |
| a node runs one typed job at a time, token-gated, and merges shards by key without overwriting a verdict | `lab/node.py` (`JobSupervisor`, `merge_store`) | `test_a_node_serves_status_and_jobs.py` |
| every deferred import resolves | `tests/property` | `test_deferred_imports_lock.py` |
| **each axis declares the knob its ladder walks** | `lab/knobs.py`, `hyperparameters()` | `test_declared_knob.py` |

## The measurement record (what the runs found)

The numbers are the atlas; the defects are what each run cost to learn them.
Twenty-one defects are recorded and seventeen are closed; I9
(D19's refusal half) closed in round 3b, and D21's death is re-scoped to
I10. The record's shape, in
one table:

| class | defects | what it taught | state |
|---|---|---|---|
| a primitive does not train on its declared default | D1–D7 | a declared default is a claim: seven laws read at chance at their own value | closed |
| a capability pairing is refused, not broken | D17 | 10 of 15 errors were refusals; the queue 27 → 17 work items | closed |
| a declaration narrower than the working point | D18, D19 | the ladder reads a declared range, and a point outside it is not a measurement | closed (D18; D19's clamp, and its refusal as I9) |
| an artifact written from the slice | D20 | the file is the store's matrix, not the run's rows | closed (I4) |
| a cost model decides the run | D4, D8, D9, D13, D16 | a price belongs to the box that paid it; a cap never aborts a run | closed |
| a declared floor crashes the worker | D21 | steps were already bounded (protocol rule 1); a worker lost past budget reads `timeout`, and the SIGKILL itself is memory under load | closed-re-scoped (I7; mechanism to I10) |
| a refusal has no reason | 2f | a refusal names the cause `patterns` already computed | closed (I5) |

## Definition of done (the loop turns unattended)

A fresh session, with no context, runs one round and gets a page:

```bash
uv run comp round --plan --lane measure --tasks digits,copy_task
uv run comp round --run
uv run comp round --close
```

and the close names the next batch, the page cites its rows, and
`uv run comp health --check` fails if any of it regressed. No human names the
defect; the defect names itself, carries its probe, and its fix is gated. The
next batch comes from the queue and publish priorities — a defect class ahead
of any `propose` suggestion while Class I/II items are open. A round that
cannot name its page is not a round.

## Verified state at handoff

```
uv run pytest tests/unit/lab tests/property/test_declared_packages_import.py
                                      # 101 passed, ~5 min (100 lab + the import lock)
uv run pytest tests/unit/lab tests/property/test_illegal_is_a_type.py \
  tests/property/test_one_declaration_lock.py
                                      # 105 passed, 5:08 (round 1's batch)
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp sweep --tasks digits --seeds 1 --workers 3 --threads 2 \
  --store results/lab/sweep126.sqlite3
                                      # 439 cells, 67 rows: 40 healthy / 12 below
                                      # / 10 illegal / 5 error, 1 crash (D21)
uv run comp sweep --tasks digits --seeds 1 --workers 3 \
  --store results/lab/sweep126.sqlite3
                                      # a second invocation measures 0 cells (~6 min)
uv run comp queue --store results/lab/sweep126.sqlite3
                                      # 17 ranked entries (was 27 before D17)
uv run comp patterns --tasks digits,copy_task --store results/lab/campaign.sqlite3
                                       # ridge task-dependent (+0.0250/−0.0221,
                                       # I²=0.75, copy_task pooled after I6);
                                       # attention single-task, copy cells timeout
uv run comp propose --tasks digits,copy_task --store results/lab/campaign.sqlite3
                                       # exit 1; attention refusal names copy_task's
                                       # 5 timeout rows; ridge/adafactor task-dependent
uv run pytest tests/unit/lab/test_a_round_declares_its_batch.py \
  tests/unit/lab/test_a_round_measures_only_the_missing_cells.py \
  tests/unit/lab/test_a_round_closes_with_one_next_batch.py
                                       # 14 passed (round 2's locks: R1 8, R2 3, R3 3)
uv run pytest tests/unit/lab         # 116 passed, 5:16 (100 at round 1 + 16 new)
uv run pytest tests/property/test_illegal_is_a_type.py          # 3 passed (I1)
uv run pytest tests/property/test_one_declaration_lock.py       # 3 passed (I2)
uv run pytest tests/unit/lab/test_slice_does_not_shrink_the_matrix.py  # 2 passed (I4)
uv run pytest tests/unit/lab/test_a_refusal_names_its_cause.py  # 3 passed (I5 + I6 timeout cause)
uv run pytest tests/unit/lab/test_health_baseline.py            # 2 passed: the floor (I3)
uv run python -c "from pathlib import Path; from computronium.lab import health; \
print(len(health.check(health.read(Path('results/lab/health.json')), \
health.read(health.BASELINE))))"
                                      # 0: no regression against the 67-row floor
uv run pytest tests/property/test_deferred_imports_lock.py   # 0 dead deferred imports
uv run pytest tests/unit/lab/test_declared_knob.py           # 5 declared-knob locks
uv run pytest tests/primitives        # 128 passed, 132 skipped
uv run comp record --task digits --axis update --primitive adam
                                      # sentence + patch site, citing the row
uv run ruff check computronium/lab    # clean
uv run pyright computronium/lab       # 0 errors
uv run comp round --plan --lane measure --tasks xor --axis plasticity --seeds 1 \
  --workers 2 --threads 2 --budget-minutes 90 \
  --store /tmp/opencode/round-e2e/lab.sqlite3 --report /tmp/opencode/round-e2e/report.md \
  --pilot /tmp/opencode/round-e2e/pilot.json
                                       # declared 6 cells before any spend (tmp store)
uv run comp round --run --workers 2 --threads 2 --store /tmp/opencode/round-e2e/lab.sqlite3 \
  --report /tmp/opencode/round-e2e/report.md --pilot /tmp/opencode/round-e2e/pilot.json
                                       # measured 5 new cells; the rest already measured
uv run comp round --close --store /tmp/opencode/round-e2e/lab.sqlite3 \
  --report /tmp/opencode/round-e2e/report.md
                                       # one page, one next batch (conflict_adaptive)
uv run pytest tests/unit/lab/test_a_settle_past_its_tolerance_times_out.py \
  tests/unit/lab/test_pool.py        # 6 passed (I7; plant: elapsed branch off fails)
uv run python scripts/probes/lazy_tolerance.py
                                       # 1e-4/1e-6 both ok ~110 s, 30/30 steps, converged=0
uv run comp patterns --tasks digits,copy_task --store results/lab/campaign.sqlite3
                                       # attention consistent pooled +0.0395 I²=0.00
                                       # (each task vs its own tuned reference)
uv run comp claim --task digits --registration configs/lab/digits_33efaac81b0d6423_04cebdb5e5a5c60e.json \
  --config /tmp/opencode/claim_config.json --store results/lab/claim_attention.sqlite3 \
  --workers 3 --threads 2             # +0.0361 CI [0.0044, 0.0644] p=0.122 coordinate, exit 1
uv run comp claim --task copy_task --registration configs/lab/digits_33efaac81b0d6423_04cebdb5e5a5c60e.json \
  --config /tmp/opencode/claim_config.json --store results/lab/claim_attention.sqlite3 \
  --workers 3 --threads 2             # +0.0531 CI [0.0183, 0.0879] p=0.012 claim, replicated, exit 0
uv run pytest tests/unit/lab/test_an_out_of_domain_point_is_illegal_at_compose.py
                                      # 8 passed (I9; written pre-fix: 5 failed;
                                      # plant: refusal branch off -> 5 failed)
uv run python scripts/probes/sparsity_out_of_domain.py
                                      # 0.5 composed; 5.0/50.0 refused at compose
uv run python -c "from computronium.lab.cell import CellSpec, run_cell; \
from computronium.lab.space import Box; \
r = run_cell(CellSpec(box=Box(substrate='sparse').with_(params={'substrate.sparsity': 5.0, 'update.step_size': 0.1}), task='digits', seed=0, epochs=1, fidelity='L0', threads=2)); \
print(r.status, r.cause)"          # error illegal (no training)
uv run pytest tests/unit/lab tests/property/test_deferred_imports_lock.py
                                      # 128 passed, 4:49 (127 lab + deferred lock)
uv run pytest tests/unit/lab/test_a_node_serves_status_and_jobs.py
                                      # 11 passed, ~10 s; plants: token off,
                                      # one-job guard off, merge -> REPLACE
uv run comp node                      # exit 2: names --serve/--node/--shard/--coordinate
uv run ruff check computronium/ontology/system.py computronium/ontology/substrate/_substrate.py \
  computronium/ontology/substrate/__init__.py \
  tests/unit/lab/test_an_out_of_domain_point_is_illegal_at_compose.py \
  scripts/probes/sparsity_out_of_domain.py   # clean (format too)
uv run pyright computronium/ontology/system.py computronium/ontology/substrate/_substrate.py \
  computronium/ontology/substrate/__init__.py \
  tests/unit/lab/test_an_out_of_domain_point_is_illegal_at_compose.py \
  scripts/probes/sparsity_out_of_domain.py   # 0 errors
```

## What I got wrong, so it is not repeated

- **A lock that passes is not proven.** The three one-declaration scans pass
  on today's tree; each was planted once (a range outside `hyperparameters()`,
  a split inside one, a second union) and watched to fail before it landed.
- **A baseline is not a fix's passenger.** Its whole value is being older
  than the fix it verifies, so the commit that writes it holds no fix.
- **A round of one class is still four commits when one is a floor.** The
  type, the lock + the write, the baseline, the page: the two-commit
  aspiration is for rounds that do not move a floor.
- **A catch on a message is a verdict on a message.** `_compose_cell` caught
  `ValueError`, which read a typo as "the ontology refuses this box"; the
  class stayed invisible until 7 of the store's 15 `error` rows were read by
  hand (D17).
- **Instruments per defect instead of one sweep.** D1–D7 are seven instances
  of one class; one matrix would have listed all seven on the first run.
- **Trusting declarations.** A kernel parity "passed" at one step, a step size
  "carried", a boolean knob "reached": each was a claim, and a claim needs a row.
- **A lock that cannot fail.** `test_lab_boundary_lock` parsed ASTs and passed
  while every module it guarded was unimportable.
- **A ladder where the defect is a law.** `cascade_synapse` was queued as "needs
  its own knobs"; the cascade multiplied where Benna–Fusi divides.
- **A cost model with the power to abort.** `pilot.price` raising took the
  whole sweep down on a cell it could not price.
- **A cache key that is a claim.** `(task, fidelity, epochs)` said every box
  costs the same; a price belongs to the cell that paid it.
- **A ladder's resolution is an assumption.** Three points across four decades
  read `muon` 0.169 where five points read 0.761.
- **A parameter in a signature is not a parameter at the run.** `watchdog_for`
  took `workers`, charged it, had a test, and `cli._timeout` never passed it.
- **A law blamed for a call site.** `spectral_constrained` was queued as
  superlinear; the timeouts were `2 × solo` instead of `2 × solo × workers`.
- **A name a factory accepts is not a knob the rule reads.** `feedback_scale`
  is accepted by seven credit primitives and read by one; 35 cells moved no
  verdict.
- **A slice wrote the whole report.** `comp sweep --axis credit` wrote 18
  `health.json` rows over the 67-row matrix.
- **One round per defect.** Three sessions each spent a session on one row,
  and two of the rows (D20, I5) came from the same call. Batch the class.
- **A priced pilot for every box cannot exist as stated.** An illegal box
  refuses at compose and a training-failing box fails its pilot, so neither
  can ever hold a price (round 2, measured on xor: `diffusion` refused by
  the probe, `fast_weights` at the default step failing its pilot). Both are
  priced by what they already paid — the refusal, or a stored row's
  walltime — or the plan dead-ends on its own remedy.
- **The declaration must match the sweep's own walk.** `_sweep_rows` ignores
  `--limit` and walks the full matrix: a limit-1 plan under-declared its
  batch tenfold and timed out mid-round at 43 rows (the store resumed it,
  which is the point of the keys). The plan now declares the full walk.
- **A probe over the whole matrix is a walltime.** Composing 73 boxes at
  plan time took the CLI lock tests over the 5 s discovery wall; the probe
  is mocked in the command tests and kept real in one direct test.
- **A crash row is not a settle diagnosis.** D21 read for a session as "the
  declared floor crashes the worker"; measured, the cell is ordinary
  (~110 s, 1.8 GB at both tolerances, steps bounded by protocol) and died
  by external SIGKILL at a fifth of its budget under shared load. Read the
  timeline against the siblings before blaming the law.
- **A common control confounds the step.** Pairing copy_task's treatments
  (step 0.0032) against digits' 0.1 reference read attention task-dependent
  (+0.0961, I²=0.86); against copy's own tuned reference it pools consistent
  (+0.0375, I²=0.00). Per-task references are not a courtesy — they are the
  unconfounded contrast. And the gate word `replicated` is not the verdict:
  read the contrast (`claim` needs CI above margin *and* p < alpha).
- **A clamp on the ladder is not a refusal at compose.** `knobs.clamp` kept
  every new ladder point inside the declared domain, but a box naming
  `sparsity=5.0` directly still composed and trained to a `runtime_error`
  row — and reading `hyperparameters()` inside `validate` tripped I2's
  second-union scan on the first attempt. One constant both read, and the
  refusal where every compose passes (`validate`), is the shape that held.

## Do not

- Do not read a contrast as evidence while the control is at its bar
  (`report.reference_clean` names the gap).
- Do not lower the bar or the seed floor to make the run claim.
- Do not treat the `xor` reference at chance as a verdict on gradient: the
  chance was the kernel rung.
- Do not tune or run a contrast below the task's `learning_floor`.
- Do not trust a one-step parity gate for a training rung.
- Do not copy one knob across primitives: a step size belongs to the rule that
  declares it.
- Do not call a primitive broken from one cell: ladder its own range first —
  but if the ladder cannot lift it, read the law.
- Do not let a cost model abort a run: an unpriced cell gets a fallback cap
  and records its own row.
- Do not price a ladder from one of its points, or a pooled cell from a solo
  pilot.
- Do not read a ladder that misses the working range as a verdict on the
  primitive: five points is one decade per step, three is two.
- Do not refresh the health baseline in the same commit as a fix.
- Do not propose an interaction from an unclean or saturated control.
- Do not record a number without the row that produced it.
- Do not lock a knob's method instead of its call site.
- Do not read a one-cell row as a verdict on a primitive whose axis has no
  declared ladder.
- Do not call a pairing refusal a broken primitive: an illegal cell is work
  for the design.
- Do not read a factory's `accepted_params` as the knobs a rule reads.
- Do not write the matrix from the slice a run walked.
- Do not keep a range table beside the schema.
- Do not fix a single row when the class is one call away: batch it.
- Do not mix a fix batch with a measure batch in one round.
- Do not spend on a round that cannot name its page.
- Do not prove a lock by passing it: plant the defect once and watch it fail.
- Do not land a baseline in the commit of the fix it verifies.
- Do not read `except ValueError` around a compose as a refusal: the refusal
  is a type, and a typo is work.
- Do not add a discovery step, quota or ledger: a `propose` suggestion is an
  ordinary box competing under the existing priorities, behind open Class
  I/II defects and pages in hand.
- Do not chase a claim while Class I/II defects are open: finishing the queue
  by class is how the numbers stop being mediocre.
- Do not call a finished queue "all healthy": a row closes by a fix with a
  lock or by refutation with a named cause.
- Do not point two writers at one store: a node owns its store; the
  coordinator merges shard stores by key and counts conflicts.
- Do not price a watchdog on one host and run the cell on another: a pilot
  is machine property, and `/v1/calibrate` exists so assignment, not the
  watchdog, absorbs the difference.
- Do not treat a merge conflict as noise: two verdicts for one declaration
  is a defect with a cause to find (I16).

## Open decisions (each needs one named choice)

| # | decision | options | owner |
|---|---|---|---|
| I12 | **A3** pooling | adopt `statsmodels.combine_effects` (a new wheel in the core install) and verify it against the stored rows before deleting the hand-rolled version | dependency + port |
| I13 | **A4** store | keep SQLite for the append-only cell log and export to DuckDB for analysis, or move the store | the store has no measured defect; decide after round 3 |
| I14 | **`evidence/`** | keep it: `validation/preregistration.py` reads its `DEFAULT_MIN_SEEDS` and `lab/stats.py` reaches `paired_comparison` through it; state the role (the durable claim/evidence record and the seed policy) here | the plan's own row |
