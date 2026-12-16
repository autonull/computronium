# TODO147 — fit an explicit width before building it

## Why

`TODO146.md` left 19 live legal clusters. Six of them were `instrument`
kills at 0.0 s on legal parameter-variant `digits` search cells:

| hash | geometry | hidden_dim | layers | heads |
|---|---|---:|---:|---:|
| `1f1dbae7f5` | attention | 2088 | 6 | 20 |
| `fb46186dc7` | causal_transformer | 2113 | 1 | 11 |
| `79e86ac57c` | attention | 2809 | 4 | 14 |
| `b58d13c6c1` | causal_transformer | 3948 | 4 | 13 |
| `9d0b193a98` | feedforward | 1955 | 5 | 0 |
| `d54bbfff3e` | feedforward | 2539 | 4 | 0 |

Retrying them under the current code reproduced the signal 9 at 0.0 s.
`compose_configs` on `1f1dbae7f5` was killed by the host OOM killer:
`_fit_geometry` ran its budget binary search by building the raw explicit
width (`smallest = build(1)` and every candidate), while
`geometry_param_count` builds the full geometry module. One attention
candidate at hidden_dim 2088 x 6 layers is about 1.25 GB of parameters;
the host killed the worker before `_fit_explicit_width` could shrink it.

The retry also exposed three more gaps:

- **Three illegal parameter boxes still disagree with `refusal_for`.** The
  `pc_alm` dual-scale and beta-ceiling errors from `SystemConfig.validate`
  are not in the legality code; `refusal_for` says legal and the loop may
  queue them forever. They stay `TODO128` R3's.
- **The post-fix retry carried the pre-fix code version.** `_git` stripped
  the whole `git status --porcelain` text, so the first line lost its
  leading status space and the first dirty path was read as
  `omputronium/...` and dropped. The code version did not move while the
  width fix was dirty.
- **The fitted cells expose real failures.** `1f1dbae7f5` and
  `79e86ac57c` measured ok; `fb46186dc7` and `b58d13c6c1` raised a
  causal-transformer token shape mismatch; `9d0b193a98` and
  `23facc1770` were non-finite; `d54bbfff3e` timed out at 600 s.

**Status: closed 2026-12-16.** Successor to `TODO146.md`.

## Done when

- [x] `_fit_geometry` routes an explicit `hidden_dim` to an exponential
      width search from the smallest valid width; it never builds the raw
      width. Ground-truth counting stays near the fit. Locks:
      `tests/unit/experiment/test_an_explicit_width_fits_before_building.py`
      (2 passed).
- [x] `1f1dbae7f5` fits 2088 → 20 (30,310 params), `79e86ac57c` fits
      2809 → 21 (49,213), `9d0b193a98` fits 1955 → 102 (49,684) and
      `d54bbfff3e` fits 2539 → 84 (49,150); the width fit takes ~0.04 s.
- [x] The six instrument cells are retried under clean code
      `9a64e51a6bd3`: `1f1dbae7f5` and `79e86ac57c` measure ok;
      `fb46186dc7` and `b58d13c6c1` raise a shape mismatch;
      `9d0b193a98` is non-finite; `d54bbfff3e` times out at 600 s.
- [x] The first dirty code path moves the code version; lock
      `test_the_first_dirty_code_path_is_in_the_version`.
- [x] Final failure map: 1,041 clusters = 720 expected, 300 resolved,
      21 live (instrument 11, illegal 3, timeout 3, numerical 2, error 2).
      Probe `scripts/probes/todo147_width_fit_census.py`; log
      `logs/todo147_width_fit_census.log`.
- [x] `AGENTS.experimenting.md` does not need a new methodology rule:
      this is a compose implementation defect, not a new evidence rule.
- [x] `ruff format`, `ruff check`, `pyright` on the changed files and the
      focused locks are green.

## Audit (2026-12-16 at `282951eb`)

`scripts/probes/todo147_width_fit_census.py` reads the live map with the
live instruments:

```text
failure clusters: 1041
states: expected 720, live 21, resolved 300
live causes: error 2, illegal 3, instrument 11, numerical 2, timeout 3
width 1f1dbae7f5: 2088 -> 20 (30310 params)
width fb46186dc7: 2113 refused: tensor (5) != (6)
width 79e86ac57c: 2809 -> 21 (49213 params)
width b58d13c6c1: 3948 refused: tensor (14) != (15)
width 9d0b193a98: 1955 -> 102 (49684 params)
width d54bbfff3e: 2539 -> 84 (49150 params)
```

Before the width fix, the six cells failed `instrument` at 0.0 s with
signal 9 from outside; the map had 1,037 clusters / 19 live legal.
After the fix and retries, the map has 1,041 clusters / 21 live legal.

| # | instrument | what the code does | evidence | consequence |
|---|---|---|---|---|
| 1 | explicit width fit | `_fit_geometry` builds the raw width in its budget search | `experiment/kernel/compose.py:388-447` | host OOM takes the worker at 0.0 s on a legal search cell |
| 2 | explicit width search | `_fit_explicit_width` starts at raw width - 1 | `experiment/kernel/compose.py:489-527` | still builds a huge candidate for wide boxes |
| 3 | code version | `_git` strips the leading status space of porcelain | `measure/batch.py:130-145` | the first dirty code path never moves the version |
| 4 | retries | six instrument cells were live legal failures | retry batches `180800`, `180811` under `9a64e51a6bd3` | two ok, two shape errors, one numerical, one timeout |

## Design decisions (binding for this plan)

- **A width fits before it builds.** For an explicit `hidden_dim`, the
  width search starts at the smallest valid width (the head count for
  attention / causal_transformer) and doubles until the budget breaks,
  then bisects. The raw explicit width is never built. Counting stays
  ground truth: `geometry_param_count` builds only candidates near the
  fit.
- **Derived sizing keeps its budget search.** A box with no explicit
  `hidden_dim` keeps the existing binary search over the budget; the
  explicit path is separate.
- **The first dirty code path counts.** Read `git status --porcelain`
  without stripping its leading status space; only strip the trailing
  newline. A dirty code change must move the code version.
- **No legality change.** The three `pc_alm` parameter boxes stay
  `TODO128` R3's; `refusal_for` and `SystemConfig.validate` are not
  reconciled here.
- **No new primitive, task family or knob sweep.** These are existing
  legal search cells, measured at their recorded schedules.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | width-fit census | six live legal clusters failed at 0.0 s with hidden_dim 1955-3948 | probe `scripts/probes/todo147_width_fit_census.py`; log `logs/todo147_width_fit_census.log` |
| 2 | explicit width fit | `_fit_geometry` builds the raw explicit width through its budget binary search | exponential `_fit_explicit_width` from the smallest valid width; locks `test_an_explicit_width_fits_before_building.py` |
| 3 | dirty code version | first `git status --porcelain` line lost its leading status space | `_git(..., strip=False)` for status; lock `test_the_first_dirty_code_path_is_in_the_version` |
| 4 | retry round | six instrument cells were live legal failures | retry under clean `9a64e51a6bd3`: 1f1 and 79e ok; fb4/b58 shape error; 9d0 numerical; d54 timeout |
| 5 | final map | 1,041 clusters = 720 expected, 300 resolved, 21 live | live causes instrument 11, illegal 3, timeout 3, numerical 2, error 2; probe log above |
| 6 | close-out | plan and handoff | `TODO146.md` points to `TODO147.md`; `TODO147.md` names the next round (`TODO148.md`) |

## Non-goals (closed — do not re-litigate)

- No legality reconciliation for the three `pc_alm` parameter boxes:
  they remain `TODO128` R3's.
- No shape fix for the causal-transformer vision token mismatch
  (`fb46186dc7`, `b58d13c6c1`).
- No numerical fix for `lazy` + `temporal_trace` / `forward_tangent`
  (`23facc1770`, `9d0b193a98`).
- No retry of the 600 s timeouts (`d54bbfff3e`, `mnist`, `split_mnist`
  ternary causal-transformer).
- No deletion of old failure rows; no new primitive, task family or knob.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | drafted | At `282951eb`, 19 live legal clusters; six `digits` parameter-variant instrument failures have hidden_dim 1955-3948; `compose_configs` on `1f1dbae7f5` OOM-kills the process. |
| 2026-12-16 | explicit width fit | `11970183`: `_fit_geometry` starts an explicit width at the smallest valid width and runs an exponential search; `_fit_explicit_width` drops raw-width candidate builds. Locks: `test_an_explicit_width_fits_before_building.py` 2 passed; fits 1f1 2088→20 (30,310), 79e 2809→21 (49,213), 9d0 1955→102 (49,684), d54 2539→84 (49,150) in ~0.04 s each. |
| 2026-12-16 | dirty code version | `8099afe3`: `_git` takes `strip`, status reads porcelain raw; lock `test_the_first_dirty_code_path_is_in_the_version` passes; current clean version `9a64e51a6bd3`. |
| 2026-12-16 | retry round | Under clean `9a64e51a6bd3`, retry batches `180800` (epochs 1) and `180811` (epochs 4): `1f1dbae7f5` ok 0.0806, `79e86ac57c` ok 0.1278; `fb46186dc7` shape error 5 vs 6, `b58d13c6c1` shape error 14 vs 15; `9d0b193a98` numerical 9.8 s; `d54bbfff3e` timeout 600 s. The three `pc_alm` parameter boxes remain illegal. |
| 2026-12-16 | final census | Probe reads 1,041 clusters = 720 expected, 300 resolved, 21 live; live causes instrument 11, illegal 3, timeout 3, numerical 2, error 2; log `logs/todo147_width_fit_census.log`. Locks: width-fit 2 passed, code-version suite 13 passed; `ruff format`, `ruff check`, `pyright` clean on changed files. |

## Remaining work

None for TODO147: the explicit width fit no longer builds the raw width,
the first dirty code path moves the version, and the retried instrument
cells are resolved or named. The next round is `TODO148.md`; it reads the
21 live legal clusters first. After that read, 11 are resolved and the map
reads 1,041 clusters = 720 expected, 311 resolved, 10 live. The 21 were:

- 11 `instrument` clusters: the memristor `dynamics=lazy` repeat kills
  (7 rows), six legal coverage-pair repeat kills, and four `digits`
  parameter-variant instrument clusters.
- 3 `illegal` `digits` parameter boxes: `pc_alm` dual scale and beta
  ceiling; `refusal_for` says legal but `SystemConfig.validate` refuses.
- 3 `timeout` clusters: `digits` `pc_alm` + `thermodynamic_contrast`,
  `mnist` and `split_mnist` ternary causal-transformer.
- 2 `numerical` clusters: `digits` `lazy` + `temporal_trace` /
  `forward_tangent`.
- 2 `error` shape mismatches: `digits` `causal_transformer` +
  `forward_tangent` / `zeroth_order`.
