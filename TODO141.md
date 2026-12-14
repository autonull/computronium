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

**Status: active, drafted 2026-12-14.** Successor to `TODO140.md`.

## Done when

- [ ] The developer guide's lock list names live tests, and the command runs
      green.
- [ ] No live page names a path that is not on disk, except the record pages
      this file archives or marks as records.
- [ ] The census probe reports zero missing paths on live pages.
- [ ] Docs tier green (the round is docs-only; no release pass).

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
| 1 | developer guide lock list | 5 of 6 tests absent; the list is the guide's "never bypassed" contract | replace with live kernel-path locks (isolation, dynamics wiring, public surface, layering, registry completeness, axes/capabilities totality); run the command green |
| 2 | three archived scripts | `kernel_dev.py`, `scaffold_kernel.py`, `validate_composition.py` moved to `scripts/archive/` | point at the archive paths |
| 3 | six missing test names in README/developers | 5 store-era names lost their tests with the store; `test_unified_kernel.py` was already dropped from the evidence table | drop the store-era names; keep only live tests |
| 4 | `docs/DASHBOARD.md`, `metric_provenance.md`, `hpo_protocol.md`, `joint_system_composition.md`, `hardware_targets.md` | one absent path each | repoint or drop per page |
| 5 | four record pages | 14 absent paths in pages that record past audits | decide once: archive them (the TODO140 pattern) or leave as records |
| 6 | lock the class | nothing runs the path census | move the probe to `scripts/probes/` and record it as the round's ruler; no gate hook (the site is gitignored, a fresh clone has no twin) |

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
