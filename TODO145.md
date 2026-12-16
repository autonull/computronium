# TODO145 — a legal failed attempt is not coverage

## Why

`TODO144.md` closed the stale-refusal blind spot: a legal pair whose stored
row was a retired `refused` now returns to the loop and fails the gate. The
same shape remains for the other two failed classifications.

On 2026-12-16 the live instruments read `results/exp` as:

- **86 batches, 5,752 rows** — 4,597 ok, 748 refused, 338 error, 69 timeout.
- **1,594 legal** pairs: 1,557 measured, **34 blocked**, **3 unattributed**.
- **786 illegal** pairs: 717 refused, 59 not_measured, 8 measured,
  2 unattributed.
- `coverage_gate` **PASS**; no reason names the 37 legal pairs.

A legal `blocked` or `unattributed` entry is not a measurement either:

- **The gate calls it finished.** Before this plan `_UNFINISHED` was
  `not_measured`, `thin`, `refused` (`measure/report.py:44`, gate at
  `:310-335`), so PASS covered 37 legal pairs that have no scored ok row.
- **The loop never queues it.** `_stage_for` returned `startup` only for legal
  `not_measured`/`refused` and `short` only for `thin`; `blocked` and
  `unattributed` returned `None` (`measure/loop.py:236-250`).
- **The rows are old failed attempts, not verdicts.** All 37 entries come
  from 2026-12-12 batches. The 34 blocked entries carry 37 rows: 36
  `Abnormal termination: signal 9 from outside` and one timeout; the 3
  unattributed carry two `closed_form_ridge` graph runtime errors and one
  `conv` timeout. `TODO143`'s probe already re-ran the two graph ridge cells
  and they trained; the rows were never rewritten as ok.

`AGENTS.experimenting.md` says a low cell is a defect probe first, and a
refusal is a box statement, never a measurement verdict. A legal pair that
failed in an old attempt belongs to the same rule: it is unfinished, queued
again after a code change, and a live defect or capability gap if it fails
under the current code.

There is a second, related report gap: the failure map grouped all non-ok
rows across history (`measure/report.py:311-353`), so a cluster already
settled by a later ok row counted as a live failure. The 1,036 clusters
include **259 resolved** with a later ok row for the same task/system and
777 without. After the fix, the failure map carries `resolved` and marks
those 259; `build_report` counts only the 777 live clusters.

**Status: closed 2026-12-16.** Successor to `TODO144.md`.

## Done when

- [x] A legal `blocked` or `unattributed` pair fails `coverage_gate`; an
      illegal one passes. The ratchet compares the same unfinished set.
      Lock: `test_the_coverage_check_counts_legal_pairs.py` extended with
      legal/illegal `blocked` and `unattributed` cases.
- [x] The loop queues a legal `blocked`/`unattributed` entry at `startup`
      only while its latest attempt predates the current code version; an
      illegal entry never enters, and a repeat failure under the current
      code is not requeued. Lock:
      `test_a_legal_blocked_entry_is_retried.py` plus the existing
      `test_an_illegal_entry_is_never_pending.py`.
- [x] The 37 legal gaps each carry scored ok rows from the round's code:
      16 pairs measured under `0fb873d1`, then 21 under `ef24deb2` after the
      memristor setup fix. The 34 blocked pairs were retried with workers 1,
      the two graph `closed_form_ridge` pairs passed, and `optical_mnist_sim`
      `conv` passed; the one `memristor_simulation` `dynamics=lazy` lazy
      seed 0 error was retried to ok at 180.4 s. A repeat failure was
      triaged as a live defect (memristor setup OOM, item 8).
- [x] Legal `blocked` and `unattributed` counts are 0; the gate is PASS at
      1,594 legal (1,557 measured, 34 blocked, 3 unattributed before the
      round; 1,594 measured after it). If every cell trains, the loop
      spends the 74-row floor: 37 startup seed 0 / 2 epochs, then 37 short
      seed 1 / 1 epoch.
- [x] `coverage_entries` / `_stage_for` use the latest row's code version:
      an old failed attempt is retried once; a new failure under the
      current code is a live defect, not a loop pending item.
- [x] The failure map marks a cluster **resolved** when the same task and
      system has a later ok row; report findings count only live clusters.
      Lock: `tests/unit/measure/test_a_resolved_failure_cluster_is_history.py`.
- [x] `AGENTS.experimenting.md` names the legal-failed-attempt rule and the
      resolved-cluster rule. `TODO144.md`'s remaining-work handoff is
      unchanged: the 56-row legality drift and 8 illegal measured entries
      stay `TODO128` R3's.
- [x] Code round green: `static` plus the fast suite; the release pass at
      the round close.

## Audit (2026-12-16 at `35ab1579`)

Probe `scripts/probes/todo145_legal_gap_census.py` reads `results/exp`
with the live instruments (`coverage_entries`, `coverage_gate`,
`order_entries`) and the row corpus (`logs/todo145_legal_gap_census.log`):

```text
store: 86 batches; 5752 rows
status: error 338, ok 4597, refused 748, timeout 69
legal: 1594 (blocked 34, measured 1557, unattributed 3)
illegal: 786 (measured 8, not_measured 59, refused 717, unattributed 2)
gate: FAIL; ['34 legal entries blocked', '3 legal entries unattributed']
legal unfinished: 37 entries; price 2231.6 s
  blocked: 34 entries; price 2198.7 s; instrument 34
  unattributed: 3 entries; price 32.9 s; runtime_error 2, timeout 1
by task: tiny_shakespeare 14, memristor_simulation 7, pubmed 3,
  citeseer 2, kmnist 2, mnist 2, usps 2, cifar10 1, dvs_gestures 1,
  fashion_mnist 1, optical_mnist_sim 1, split_mnist 1
failure clusters: 1036; resolved with a later ok row: 259;
  without: 777
unresolved error/timeout rows: illegal 70, instrument 49, numerical 2,
  runtime_error 5, timeout 5
```

The drafted pre-fix census read gate PASS over the same 37 legal pairs
(`logs/todo145_legal_gap_census.log`); after items 2–4 the same census
reads gate FAIL with the two reasons above. The 1,594 legal and 786
illegal counts are unchanged.

The final round (`da7cd885`, after the memristor setup fix) reads:

```text
store: 102 batches; 5900 rows
legal: 1594 (measured 1594)
illegal: 786 (measured 8, not_measured 59, refused 717, unattributed 2)
gate: PASS; []
legal unfinished: 0 entries; price 0.0 s
failure clusters: 1037; resolved with a later ok row: 298;
  without: 739
unresolved error/timeout rows: illegal 70, instrument 17, numerical 2,
  runtime_error 3, timeout 3
```

All 37 legal gaps are measured; the 21 final pairs ran under code
`ef24deb2` and the 16 earlier pairs under `0fb873d1` (both after the
TODO145 gate/loop code). The one `memristor_simulation`
`dynamics=lazy` seed 1 error is paired with its seed 0 ok (180.4 s) from
the targeted retry, so the entry is measured at both seeds.

The 37 legal unfinished entries by option: `geometry=conv` 8,
`dynamics=lazy` 2, `plasticity=closed_form_ridge` 2,
`credit=forward_tangent` 2, `credit=zeroth_order` 2,
`geometry=causal_transformer` 2, `plasticity=routing` 2, then one each
for `tile`, `nca`, `hybrid`, `local_goodness`, `pepita`, `target_inversion`,
`analog`, `optical`, `quantum`, `adafactor`, `adam`, `lion`, `mean_norm`,
`natural_gradient`, `ortho_adam`, `riemannian_orthogonal`, `schedule_free`.

The 34 blocked entries are 37 rows from seven `loop-pass-0000-20261212…`
batches (36 signal 9, one timeout); all predate the current code version.
The 3 unattributed entries are `citeseer` and `pubmed`
`plasticity=closed_form_ridge` (`Class values must be non-negative`) and
`optical_mnist_sim` `geometry=conv` (timeout). The two graph ridge cells
already pass in `TODO143`'s probe; the store never recorded their ok rows.

The failure map still presented the 19 `geometry=graph` /
`causal_transformer` × `plasticity=fast_weights` shape errors as live
clusters even though later ok rows now exist for those systems. After
items 2–4 the map has 259 resolved clusters as history and 777 live
clusters; after the round the final map has 298 resolved and 739 live
(5,900 rows). The final unresolved non-ok rows besides illegal errors
are instrument 17, runtime_error 3, timeout 3 and numerical 2.

| # | instrument | what the code does | evidence | consequence |
|---|---|---|---|---|
| 1 | coverage gate | `_UNFINISHED` lacks `blocked`, `unattributed` | `measure/report.py:44`, `:310-335` | PASS over 37 unmeasured legal pairs |
| 2 | loop pending | `_stage_for` returns `None` for `blocked`, `unattributed` | `measure/loop.py:236-250` | the 37 never enter a pass |
| 3 | retry guard | no latest-row code version on an entry | `measure/report.py:164-183`, `measure/loop.py:320-323` | a retry cannot distinguish an old failure from a live one |
| 4 | failure map | groups all historical non-ok rows | `measure/report.py:336-395` | 266 resolved clusters look like live failures |
| 5 | timeout price | blocked/unattributed keys have no own measured time | `measure/cli.py:179-194` | 600 s fallback repeated the `optical_mnist_sim` timeout |
| 6 | analog setup | memristor effects allocate full-dataset temporaries | `domains/analog.py:74-99` | ~1.5 GB setup peak let host OOM kills take workers before batch 1; chunked setup is ~1.07 GB and a full cell runs ok at 6.9 s |

## Design decisions (binding for this plan)

- **A legal failed attempt is unfinished.** A legal pair classified
  `blocked` (instrument kill) or `unattributed` (error or timeout with no
  scored ok row) is a defect probe, not a measurement. The gate counts it
  unfinished, the loop queues it, and the experiment round retries it.
- **A retry is bounded by the code version.** The loop queues a legal
  `blocked`/`unattributed` entry only while its latest attempt predates the
  current code version. A retry under the current code that fails again is
  a live defect or capability gap, named with its test; it is not queued
  forever, and the gate stays red until it is fixed or measured.
- **Append, never delete.** A retry appends a new attempt; the old blocked,
  timeout or error row remains as history. The first two scored ok seeds
  make the entry measured.
- **A failure cluster with a later ok row is resolved history.** The map
  keeps its count and versions, adds a resolved flag, and the report's live
  finding excludes it. A cluster with no later ok row remains live.
- **The loop retries at the cheapest rung.** A legal failed entry with no
  scored ok seed queues at `startup` (seed 0 / 2 epochs); after one scored
  ok seed it is `thin` and queues at `short` (the missing seed / 1 epoch).
  No duplicate seed is run.
- **The fallback timeout is a bootstrap cap, not a price.** A pair with no
  own ok time uses the 600 s fallback; a retry that times out at the
  fallback is re-run with a measured watchdog or named as a live cost
  defect, not charged again at the same fallback.
- **No new primitive, task family or knob sweep.** The 37 are existing
  legal entries; the round measures existing systems, not a new knob.
  The 56-row legality drift and the 8 illegal measured entries stay
  `TODO128` R3's.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | census | the loop cannot see 37 legal failed entries | probe `scripts/probes/todo145_legal_gap_census.py`: 37 entries, price 2,231.6 s; 266 resolved / 770 unresolved clusters; log `logs/todo145_legal_gap_census.log` |
| 2 | gate | `_UNFINISHED` lacks `blocked`, `unattributed` | add both; legal fails, illegal passes; ratchet reads the same set; lock `test_the_coverage_check_counts_legal_pairs.py` |
| 3 | loop pending | `_stage_for` returns `None` for blocked/unattributed | legal blocked/unattributed is `startup` while the latest attempt version is older than the current code; illegal stays `None`; lock `test_a_legal_blocked_entry_is_retried.py` |
| 4 | retry version | the entry does not carry its latest attempt version | carry the latest row's batch version on the entry and compare it with the current code; a current-version failure is not pending; lock the same file |
| 5 | experiment round | 37 legal entries have no scored ok row | 16 measured under `0fb873d1`; after item 8, 21 measured under `ef24deb2`; final 102 batches / 5,900 rows; 1,594 legal measured; gate PASS; 0 legal unfinished |
| 6 | failure map | 259 resolved clusters looked live after items 2–4 | mark a cluster resolved when the same task/system has a later ok row; findings count live only; final 298 resolved / 739 live; lock `test_a_resolved_failure_cluster_is_history.py` |
| 7 | docs | methodology names stale refusals, not legal blocked/unattributed or resolved clusters | add both rules to `AGENTS.experimenting.md`; keep `TODO144`'s deferred legality work at `TODO128` R3 |
| 8 | memristor setup | full-dataset memristor effect temporaries peaked setup at ~1.5 GB; host OOM killed workers before batch 1 | chunked in-place 4096-row effects in `domains/analog.py:74-99`; setup peak ~1.07 GB; full reference cell ok 6.9 s; lock `test_memristor_effects_apply_in_bounded_chunks` |

## Non-goals (closed — do not re-litigate)

- No re-verdict of the 8 illegal-but-measured entries (4 complex and 4
  pc_alm) or the 56-row legality drift: `TODO128` R3 owns that decision.
- No change to the two stored confirm claims, their intervals, or the claim
  path.
- No gate on illegal entries: 717 illegal refused and 70 illegal error rows
  stay outside the legal list.
- No deletion of old blocked, timeout, error or failure rows: the retry
  appends and history stays.
- No new primitive, task family or knob sweep: the 37 are existing legal
  entries.
- No re-verdict of the 37 entries before retrying them under the current
  code; a repeat failure is a live defect probe, not a verdict.
- No change to the 34 blocked entries' recorded prices; the measured
  watchdog comes from the first current attempt, not the old fallback.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | drafted | Probe `scripts/probes/todo145_legal_gap_census.py` at `35ab1579`: 86 batches / 5,752 rows; 1,594 legal (1,557 measured, 34 blocked, 3 unattributed); gate PASS; 37 legal entries, price 2,231.6 s; 1,036 failure clusters, 266 resolved / 770 unresolved; log `logs/todo145_legal_gap_census.log`. |
| 2026-12-16 | gate + loop + failure map | `2d4f2090`: `_UNFINISHED` adds `blocked`, `unattributed`; `order_entries` prioritizes them; `_index_rows` carries `latest_version`; `_stage_for` queues an old legal failed attempt at `startup` and a current-version repeat is not pending; `_failure_map` adds `resolved` and sorts live first; findings count live only; report md/html name resolved. Locks: `test_the_coverage_check_counts_legal_pairs.py` 10 passed, `test_a_legal_blocked_entry_is_retried.py` + `test_an_illegal_entry_is_never_pending.py` 10 passed, `test_a_resolved_failure_cluster_is_history.py` 4 passed; measure unit suite 115 passed; the post-code probe reads gate FAIL with `34 legal entries blocked`, `3 legal entries unattributed`. |
| 2026-12-16 | experiment round | Retried all 37 legal gaps. First targeted round measured 16 pairs under `0fb873d1`: all 8 `conv`, the 2 `causal_transformer`, the graph `closed_form_ridge` pair and the cheap credits; `optical_mnist_sim` `conv` ok 29.1 s. The remaining 21 (`tiny_shakespeare` 14, `memristor_simulation` 7) first failed by host OOM kills; the memristor fix (item 8) then made all 21 measurable under `ef24deb2`: `tiny_shakespeare` 30 ok rows, `memristor_simulation` 15 ok + 1 lazy seed 1 error, closed by the lazy seed 0 ok at 180.4 s. Final census: 102 batches / 5,900 rows; 1,594 legal measured; 786 illegal; gate PASS; 0 legal unfinished; 1,037 failure clusters, 298 resolved / 739 live; unresolved error/timeout rows: instrument 17, numerical 2, runtime_error 3, timeout 3 (plus 70 illegal error rows). |
| 2026-12-16 | memristor setup defect | `da7cd885`: `MemristorSimulationTask.setup` moves the scratch effects to 4096-row in-place chunks, with the batch-size `float()` allocation also in place; setup peak 1.5 GB → 1.07 GB; full reference cell ok 6.9 s (0.9297); lock `test_memristor_effects_apply_in_bounded_chunks` passes with the semantics test; unseeded-RNG lock green. |
| 2026-12-16 | gates | `static` PASS (format, lint, pyright ratchet 0/0, identity locks 107 passed); `base` PASS (fast suite 1,993 passed / 282 skipped, import-lock 9 passed); `full` PASS (property, primitives, acceleration, unit, serial smoke; `local gates: PASS`) after adding the local `torch.manual_seed(0)` to the memristor chunk lock. |

## Remaining work

None for TODO145: all 37 legal gaps are measured, legal `blocked` and
`unattributed` are 0, the gate PASSes at 1,594 measured, the failure map
marks 298 resolved / 739 live, and the memristor setup OOM defect is
fixed with its lock.

- **The deferred legality work stays separate.** The 56-row legality
  drift and the 8 stored illegal measured rows remain `TODO128` R3's.
- **The next round is `TODO146.md`.** It separates the 739 live clusters
  into 720 expected illegal, 298 resolved history and 19 live legal
  clusters; the next round reads those 19 live clusters (instrument 11,
  illegal 3, timeout 3, numerical 2) before opening a new plan.
