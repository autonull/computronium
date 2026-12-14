# TODO141 — pages name paths the tree does not have

## Why

TODO140 closed on 2026-12-14 and repaired the builders, but the builders only
check the pages they generate. A census of every `tests/…`, `scripts/…`,
`computronium/…` and `docs/…` path named by the live pages (69 files:
`README.md`, `docs/*.md`, `docs/readme/*.md`, `docs/slides/*.md`) finds **29
paths the tree does not have**. The worst is the developer guide's own
never-bypassed lock list: five of its six tests are gone, so an operator who
runs it gets collection errors, not locks. Three more are the retired scripts
now under `scripts/archive/`.

**Status: closed (2026-12-14).** Successor to `TODO140.md`. Items 1–6 are
executed; the census reads 0 missing paths over 62 live pages.

## Done when

- [x] The developer guide's lock list names live tests, and the command runs
      green: 64 passed in 14.2 s.
- [x] No live page names a path that is not on disk, except the record pages
      this file archives or marks as records.
- [x] The census probe reports zero missing paths on live pages (62 scanned,
      `logs/todo141_path_census.log`).
- [x] Docs tier green (the round is docs-only; no release pass):
      `logs/todo141_docs_tier.log`.

## Audit (2026-12-14, at `3d780287`)

Probe: `scripts/probes/todo141_path_census.py` (reading in
`logs/todo141_path_census.log`). 68 live pages scanned, 29 missing paths:

| page | missing |
|---|---|
| `docs/readme/developers.md` → README | 6 tests + 3 scripts |
| `docs/DASHBOARD.md` | `tests/property/test_dashboard_keys_lock.py` |
| `docs/metric_provenance.md` | `tests/property/test_metric_provenance.py` |
| `docs/hpo_protocol.md` | `computronium/cli/hpo.py` |
| `docs/joint_system_composition.md` | `computronium/core/system_trainer.py` |
| `docs/hardware_targets.md` | `computronium/zoo/models/eqprop/hardware_variants.py` |
| record pages (`docs/PROOF.md`, `phantom_knob_audit.md`, `eqprop_deep_limitation.md`, `full_regression_suite.md`) | 14 paths, all records of past audits |

The lock list today:

```
test_kernel_isolation_lock.py        MISSING
test_full_import_isolation_lock.py   EXISTS
test_schema_forward_tolerance.py     MISSING
test_single_writer_enforcement.py    MISSING
test_cli_readme_lock.py              MISSING
test_atomic_append_kill_proof.py     MISSING
```

The three scripts are at `scripts/archive/{kernel_dev,scaffold_kernel,`
`validate_composition}.py`.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | developer guide lock list | 5 of 6 tests absent; the list is the guide's "never bypassed" contract | replaced with six live locks (full import isolation, dynamics wiring, public surface, layering, registry completeness, axes/capabilities totality); 64 passed |
| 2 | three archived scripts | `kernel_dev.py`, `scaffold_kernel.py`, `validate_composition.py` moved to `scripts/archive/` | the "Kernel Development Workflow" section now names the live registry checks and says the three scripts are retired to `scripts/archive/` |
| 3 | six missing test names in README/developers | 5 store-era names lost their tests with the store; `test_unified_kernel.py` was already dropped from the evidence table | the lock list and the promotion row carry live tests (`test_all_implementations.py`, `test_rung_parity.py`); the guide's testing block now reads the five tiers |
| 4 | `docs/DASHBOARD.md`, `metric_provenance.md`, `hpo_protocol.md`, `joint_system_composition.md`, `hardware_targets.md` | one absent path each | dashboard lock repointed to `test_the_dashboard_serves_the_report.py`; metric provenance no longer claims a test that does not exist; `biopl-hpo`/`cli/hpo.py` dropped (the protocol is a spec, not a script); composition path → `core/system_trainer/joint.py`; hardware guide marked a record, live surface named |
| 5 | four record pages | 14 absent paths in pages that record past audits | three linked pages carry a `> **Record.**` note (user decision); `full_regression_suite.md` (unlinked) moved to `docs/archive/20261214/`; `BENCHMARKS.md` (already a record note) marked too |
| 6 | lock the class | nothing runs the path census | probe in `scripts/probes/todo141_path_census.py` skips `docs/archive/`, gitignored twins and `> **Record.**` pages; reading in `logs/todo141_path_census.log` |

## Tier (optimized)

This round is docs-only: `docs tier` (builders' `--check` + the three page
locks + `static`), measured 100 s on 2026-12-14 (`logs/todo140_docs_tier.log`),
against ~20 min for the release. The release pass stays for rounds that change
library code.

## Non-goals (closed — do not re-litigate)

- No docs-claims gate hook: `docs/index.html` is gitignored, so a fresh clone
  cannot pass `build_site.py --check`; the builders stay an agent duty.
- Record pages keep their text unless this file archives them; a record of a
  past plan is not a live claim.
- No new lock machinery: item 1 re-points a list, it does not add a test.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-14 | drafted | 29 missing paths over 69 pages; lock list 5/6 absent; no code change. |
| 2026-12-14 | P1 | Items 1–6 executed. Lock list → six live locks (64 passed); testing block → five tiers; kernel workflow section → live registry checks (three scripts retired); promotion row → `test_all_implementations.py` + `test_rung_parity.py`; five single-path pages repointed; `> **Record.**` marker added to `PROOF`, `phantom_knob_audit`, `eqprop_deep_limitation`, `hardware_targets`, `BENCHMARKS`; `full_regression_suite.md` archived. |
| 2026-12-14 | close | Census 0 of 62 live pages (`logs/todo141_path_census.log`); docs tier + static green (`logs/todo141_docs_tier.log`: builders 7.6 s, locks 8 passed, static 107 passed). No open items. |
