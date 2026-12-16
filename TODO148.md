# TODO148 — read the live legal clusters

## Why

`TODO147.md` closed with 1,041 failure clusters = 720 expected, 300
resolved, 21 live legal. The 21 live legal clusters were:

- 11 `instrument`: the memristor `dynamics=lazy` repeat kills (7 rows),
  six loop-pass coverage-pair repeat kills, and four `digits`
  parameter-variant instrument clusters.
- 3 `illegal` `digits` parameter boxes: `pc_alm` dual scale and beta
  ceiling; `refusal_for` says legal but `SystemConfig.validate` refuses.
- 3 `timeout` clusters: `digits` `pc_alm` +
  `thermodynamic_contrast`, `mnist` and `split_mnist` ternary
  causal-transformer.
- 2 `numerical` clusters: `digits` `lazy` + `temporal_trace` /
  `forward_tangent`.
- 2 `error` shape mismatches: `digits` `causal_transformer` +
  `forward_tangent` / `zeroth_order`.

Reading them under the current code resolved 11 clusters and exposed one
defect:

- The six loop-pass coverage-pair repeats (`char_ngram` noisy,
  `circles` x3, `spiral` x2) now measure ok: 18 rows, all ok.
- The memristor `dynamics=lazy` seed 1 repeat now measures ok at
  166.9 s (1.7 GB peak RSS): the earlier signal-9 kill was host memory
  pressure, not a lazy-dynamics leak.
- The two causal-transformer shape errors were inside
  `_sinusoidal_pe`: the explicit-width fit can pick an odd `d_model`
  (the head count, 29 and 11), and `pe[:, 1::2] = cos(pos * div)` then
  assigns 15 columns into 14. The fix splits the sin and cos columns
  for any width. Retrying `b58d13c6c1` and `fb46186dc7` now measures ok.

**Status: closed 2026-12-16.** Successor to `TODO147.md`.

## Done when

- [x] The six stale loop-pass coverage-pair instrument clusters are
      retried under the current code and measure ok; the memristor
      `dynamics=lazy` seed 1 repeat measures ok. Final probe lock: no
      coverage-pair or memristor lazy live clusters remain.
- [x] An odd causal-transformer width builds a positional encoding and
      forwards. Lock: `test_an_odd_width_builds_a_positional_encoding`.
      Retry `b58d13c6c1` and `fb46186dc7` measures ok.
- [x] Final failure map: 1,041 clusters = 720 expected, 311 resolved,
      10 live (illegal 3, instrument 2, numerical 2, timeout 3). Probe
      `scripts/probes/todo148_live_legal_census.py`; log
      `logs/todo148_live_legal_census.log`.
- [x] `ruff format`, `ruff check`, `pyright` on the changed files and the
      focused locks are green.

## Design decisions (binding for this plan)

- **A width fit may pick an odd width.** The valid explicit widths are
  the geometry's own valid widths (the head count for attention and
  causal transformer); a positional encoding must support every valid
  width, including an odd `d_model`.
- **The sinusoidal last column is a sin column.** For odd `d_model`,
  `pe[:, 0::2]` carries the ceiling half (sin) and `pe[:, 1::2]` the
  floor half (cos), matching the even-width convention.
- **A retry is evidence only under the current code.** A pre-fix
  signal-9 row is not a lazy-dynamics defect when its current-code
  repeat measures ok; the row stays in history.
- **No legality change.** The three `pc_alm` parameter boxes stay
  `TODO128` R3's; `refusal_for` and `SystemConfig.validate` are not
  reconciled here.
- **No new primitive, task family or knob sweep.** These are existing
  legal search cells at their recorded schedules.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | live legal census | 21 live legal clusters after TODO147 | read with `todo148_live_legal_census.py`; retry the stale instrument cells first |
| 2 | loop-pass retries | six coverage-pair repeat kills at old code `76270d43` | `char_ngram` 4 ok, `circles` 8 ok, `spiral` 6 ok under current code; six clusters resolved |
| 3 | memristor lazy retry | seed 1 signal-9 kill under `ef24deb2` | seed 1 ok at 166.9 s, 1.7 GB peak RSS; cluster resolved |
| 4 | odd-width positional encoding | `_sinusoidal_pe` assigns ceil(d/2) cos columns to floor(d/2) slots | split sin/cos columns; lock `test_an_odd_width_builds_a_positional_encoding`; retry `b58d13c6c1` and `fb46186dc7` ok |
| 5 | final map | 1,041 clusters = 720 expected, 311 resolved, 10 live | live causes illegal 3, instrument 2, numerical 2, timeout 3; probe log above |
| 6 | close-out | plan and handoff | `TODO147.md` points to `TODO148.md`; `TODO148.md` names the remaining 10 live legal clusters |

## Non-goals (closed — do not re-litigate)

- No legality reconciliation for the three `pc_alm` parameter boxes:
  they remain `TODO128` R3's.
- No retry of the 600 s timeouts (`d54bbfff3e`, `mnist` and
  `split_mnist` ternary causal-transformer).
- No numerical fix for `lazy` + `temporal_trace` / `forward_tangent`
  (`23facc1770`, `9d0b193a98`).
- No deletion of old failure rows; no new primitive, task family or knob.
- No new "superseded" failure state in this plan: the two old instrument
  kills for `9d0b193a98` and `d54bbfff3e` remain live until a later
  round gives the failure map a state for a system whose current-code
  repeat fails with another cause.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | read + retry instrument cells | Six loop-pass coverage-pair clusters retried under the current code: `char_ngram-explore-20261216T184308` 4 ok, `circles-explore-20261216T184328` 8 ok, `spiral-explore-20261216T184328` 6 ok. Memristor lazy seed 1 ok at 166.9 s (1.7 GB peak RSS) in `memristor_simulation-retry-seed1-20261216T185000`. Map: 21 -> 14 live, resolved 300 -> 307. |
| 2026-12-16 | odd-width PE fix | `computronium/ontology/geometry.py`: `_sinusoidal_pe` slices the cosine exponent table to `d_model // 2`. Lock `test_an_odd_width_builds_a_positional_encoding` passes. Retry `digits-explore-20261216T185504`: reference, `b58d13c6c1` (29 wide, 11 layers, 113,042 params) and `fb46186dc7` (55 wide, 1 layer, 37,950 params) all ok. Map: 14 -> 10 live, resolved 307 -> 311. |
| 2026-12-16 | final census | Probe reads 1,041 clusters = 720 expected, 311 resolved, 10 live; live causes illegal 3, instrument 2, numerical 2, timeout 3; log `logs/todo148_live_legal_census.log`. Focused locks 4 passed; `ruff format`, `ruff check`, `pyright` clean on the changed files. |

## Remaining work

None for TODO148: the stale instrument retries are measured, the
odd-width causal-transformer defect is fixed, and the two remaining
instrument rows are pre-fix history for systems that fail again under
the current code. The next round reads the 10 live legal clusters first:

- 3 `illegal` `digits` parameter boxes: `pc_alm` dual scale and beta
  ceiling; `refusal_for` says legal but `SystemConfig.validate` refuses
  (`TODO128` R3's).
- 2 `numerical` `digits` clusters: `lazy` + `temporal_trace` /
  `forward_tangent` non-finite training metrics.
- 3 `timeout` clusters: `digits` `pc_alm` + `thermodynamic_contrast`
  and the `mnist` / `split_mnist` ternary causal-transformer pair.
- 2 `instrument` clusters for `9d0b193a98` and `d54bbfff3e`: old
  signal-9 kills whose current-code repeats fail numerical and timeout.
  A later round may give the failure map a superseded state, or fix the
  numerical and timeout defects and settle them with ok rows.
