# TODO142 — dead helpers in the test support modules

## Why

TODO139 closed on 2026-12-14 and deleted 10 dead private defs in
`computronium/`; its census walked only the package. The test support
modules — `conftest.py` and the `_*.py` helpers — were never audited. A
fixture no test asks for is a skip that never fires.

**Status: closed 2026-12-14.** Successor to `TODO141.md`.

## Done when

- [x] The 29 dead helpers are deleted, or kept with a recorded reason they
      are live (a string lookup, a hook pytest owns). One is kept:
      `_pin_reduction_threads`, an `autouse` fixture.
- [x] The census reports zero dead helpers.
- [x] Code round green: `static` plus the fast suite (a conftest change
      reaches no importing module, so `affected` maps nothing); the release
      pass at the round close. `run_gates.py full` green at `78681424`.

## Audit

Two readings. The drafted census (2026-12-14, at `57809ef1`) counted 18 dead
helpers by scanning each name's text. The corrected census counts 29 over the
same 21 modules. Five shapes made the first reading wrong in both directions:

| # | shape | drafted reading | correction |
|---|---|---|---|
| 1 | `autouse` fixture | `_pin_reduction_threads` dead | pytest runs it by marker; live |
| 2 | helper reached only by a dead helper | `conforms` kept, `_conforms` kept | both die at the fixpoint (`conforms` re-exports `_conforms`) |
| 3 | name two modules define | `SimpleMLP` kept by `tests/integration`'s copy | a Python reference counts only from an importing module |
| 4 | local variable shadowing a fixture | `cuda_available`, `eqprop_model` kept by `_support.py`'s locals | a binding in a scope that declares it is not a reference |
| 5 | string that names a task, not a fixture | `synthetic_classification` kept by `cross_domain.py` | only a fixture-request call's string counts |

Reading: **29 dead helpers** over 21 support modules
(`logs/todo142_test_helper_census.log`), and 21 → 19 modules after the
deletion of the two that held nothing live.

| # | file | helpers | kind |
|---|---|---|---|
| 1 | `tests/conftest.py` | `capture_screenshots`, `simple_mlp`, `sample_batch`, `mnist_quick_task`, `synthetic_classification`, `synthetic_batch`, `synthetic_vision_task`, `synthetic_lm_task`, `gpu_device`, `synthetic_batch_gpu`, `synthetic_vision_task_gpu`, `synthetic_lm_task_gpu`, `cuda_available`, `eqprop_model`, `SimpleMLP` | fixtures, class |
| 2 | `tests/primitives/_contract.py` | `case_class`, `config_reads`, `tensor_vector`, `RecordingConfig`, `_literal_config_read`, `_static_config_reads`, `_runtime_config_reads` | helpers, class |
| 3 | `tests/property/_site.py` | `load_site_builder` | helper (module emptied) |
| 4 | `tests/property/_specs.py` | `filtered_spec` | helper (kept by its `__all__` string) |
| 5 | `tests/property/_support.py` | `conforms`, `_conforms`, `settle_phases`, `_round_trip_configs` | helpers |
| 6 | `tests/acceptance/_campaign.py` | `Campaign` | class (module emptied) |

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | 14 conftest fixtures + `SimpleMLP` | no test names them; `gpu_device` is reached only by the GPU fixtures that die with it | delete; `--capture-screenshots` and its `screenshots` marker went with the only reader, and `device` (live) stays |
| 2 | `_pin_reduction_threads` | `autouse=True`, session scoped | keep: a marker call has no name reference, and `tests/property/test_determinism_thread_lock.py` holds the pin |
| 3 | seven `_contract.py` names | no caller in the contract suite | delete; `ast`, `inspect` and `import_module` imports went with them |
| 4 | `load_site_builder` | no importer of `_site.py` | delete the module |
| 5 | four `_support.py` names | no caller in the property suite | delete; `task_loss` and `System` imports went with them |
| 6 | `Campaign` | `tests/acceptance/` holds no test file and no importer | delete the module, then the directory |
| 7 | lock the census | nothing runs the probe | keep the probe as the round's ruler; no gate (a support helper has no runtime claim) |
| 8 | empty tiers | `tests/acceptance` held only item 6's module; `tests/composition` held no tracked file at all | drop both from `EXCLUDED_TIERS`, the runner's `find` and `testpaths`; the tier lock now reports a directory left with no tests instead of excluding it |

## Non-goals (closed — do not re-litigate)

- A fixture that pytest calls by name (`pytest_*`, `Test*`, `autouse=True`)
  is not a helper; the census skips the first two and roots the third.
- A helper reached by a string (`getfixturevalue("…")`, `usefixtures`) is
  live; the census counts the string's text in those calls only.
- No new lock machinery: item 7 records the probe, it does not add a test.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-14 | drafted | Census at `57809ef1`: 18 dead helpers over 21 support modules; probe written. |
| 2026-12-14 | census corrected | 29 dead at `57809ef1`: autouse root, fixpoint, import attribution, shadowed bindings, request strings (`logs/todo142_test_helper_census.log`). |
| 2026-12-14 | deletion | 29 names in 6 modules; `_site.py` and `_campaign.py` emptied and removed; `tests/acceptance` and `tests/composition` carried no tracked file. |
| 2026-12-14 | census green | `support modules: 19; dead helpers: 0`, autouse root `_pin_reduction_threads`. |
| 2026-12-14 | gates | `ruff format --check` + `ruff check` + pyright ratchet green; fast suite 2529 passed, 207 skipped; tier lock 6 passed. |
| 2026-12-14 | committed | `eee4a467`: 29 helpers in 6 modules; the two emptied modules and both empty tiers removed; gates green. |
| 2026-12-14 | release pass | `run_gates.py full` at `78681424`: property 2208, primitives 128, acceleration 266, unit 788, serial smoke ok; local gates PASS. |
| 2026-12-14 | audit corrected | The third finding undercounted: `configs/fast_suite.candidate.txt` held 111 rows naming files that no longer exist, of 271, not the two `tests/acceptance/` rows the drafted reading counted. |
| 2026-12-14 | follow-up 1 | `docs/sec/map.md` now names its own retirement: the generator is `archive/experiment_v1/computronium/experiment/documentation/sec_map.py`, the recipe's test is `archive/experiment_v1/tests/acceptance/test_extension_path.py`, and step 5 runs `sec_census` and `sec_extension.verify_row` in the archived tree instead of the removed `comp verify`. |
| 2026-12-14 | follow-up 2 | `.github/workflows.disabled/{nightly,release}.yml`: the `acceptance` input choice and both `pytest tests/acceptance` steps are gone; the input's four tiers are the four in `testpaths`. |
| 2026-12-14 | follow-up 3 | Measured the population (`tests/{unit,property,primitives,acceleration}`, 3399 passed / 207 skipped in 13m41s at `-n 2`) and regenerated `configs/fast_suite.candidate.txt` with `probe_fast_suite.py`: 193 files, every row live, no `integration` or retired tier. |
| 2026-12-14 | gates (follow-up) | `static` PASS (107 tests); fast suite 2451 passed, 285 skipped in 138.7 s. |
| 2026-12-14 | committed | `96c3fbcd`: the three findings closed; gates green. |
| 2026-12-14 | closure verified | Re-read after `TODO143.md` items 1-6 landed at `78a0ed2f`: census `support modules: 19; dead helpers: 0` (autouse root `_pin_reduction_threads`); `configs/fast_suite.candidate.txt` 193 rows, every row live; tier lock 6 passed; `run_gates.py static` PASS (107 tests). |

## Remaining work

Nothing in this plan. Four landings after its close (`TODO143.md` items 1-6)
left the census and the measured candidate list unchanged, which is the
reading items 1-8 were meant to produce.

The chain continues at `TODO143.md`; its code and measurement rounds closed
with the release pass and coverage gate recorded there. The thin block and
failure map closed; the retired DuckDB stores were dropped; the 12 drift
entries remain with TODO128 R3.

Lesson for the next census: a stale measurement artifact is not two rows but
the whole file — count every row against the filesystem, not the one tier the
round happened to delete.
