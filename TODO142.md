# TODO142 — dead helpers in the test support modules

## Why

TODO139 closed on 2026-12-14 and deleted 10 dead private top-level defs in
`computronium/`; its census walked only the package. The test support
modules — `conftest.py` and the `_*.py` helpers — were never audited. A
census of their top-level defs and classes finds **18 with no reference
outside their own definition**, 10 of them `@pytest.fixture` functions and 8
plain helpers. A fixture no test asks for is a skip that never fires.

**Status: active, drafted 2026-12-14.** Successor to `TODO141.md`.

## Done when

- [ ] The 18 helpers are deleted, or kept with a recorded reason they are
      live (a string lookup, a hook pytest owns).
- [ ] The census reports zero dead helpers.
- [ ] Code round green: `static` plus the fast suite (a conftest change
      reaches no importing module, so `affected` maps nothing); the release
      pass at the round close.

## Audit (2026-12-14, at `57809ef1`)

Probe `scripts/probes/todo142_dead_test_helpers.py` walks the 21 support
modules (`conftest.py`, `_*.py`), skips `pytest_*` hooks and `Test*` classes,
and counts each name's references outside its own definition across
`computronium`, `tests` and `scripts`. Reading:
**18 dead helpers** (`logs/todo142_test_helper_census.log`).

| # | file | helpers | kind |
|---|---|---|---|
| 1 | `tests/conftest.py` | `capture_screenshots`, `simple_mlp`, `sample_batch`, `mnist_quick_task`, `synthetic_batch`, `synthetic_vision_task`, `synthetic_lm_task`, `synthetic_batch_gpu`, `synthetic_vision_task_gpu`, `synthetic_lm_task_gpu` | fixtures |
| 2 | `tests/integration/conftest.py` | `_pin_reduction_threads` | helper |
| 3 | `tests/primitives/_contract.py` | `case_class`, `config_reads`, `tensor_vector` | helpers |
| 4 | `tests/property/_site.py` | `load_site_builder` | helper |
| 5 | `tests/property/_support.py` | `conforms`, `settle_phases`, `_round_trip_configs` | helpers |

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | 10 conftest fixtures | no test names them; `capture_screenshots` reads the `--capture-screenshots` option | delete the dead ones; keep what the option's tests reach, if any |
| 2 | `_pin_reduction_threads` | no caller in `tests/integration/conftest.py` | delete |
| 3 | three `_contract.py` helpers | no caller in the contract suite | delete |
| 4 | `load_site_builder` | `_site.py` has no users since the site locks' only reader went | delete `_site.py` if the module empties |
| 5 | three `_support.py` helpers | no caller in the property suite | delete |
| 6 | lock the class | nothing runs the probe | keep the probe as the round's ruler; no gate (a support helper has no runtime claim) |

## Non-goals (closed — do not re-litigate)

- A fixture that pytest calls by name (`pytest_*`, `Test*`) is not a helper;
  the census skips those.
- A helper reached by a string (`getfixturevalue("…")`) is live; the census
  counts the string's text, so a zero reading rules that out.
- No new lock machinery: item 6 records the probe, it does not add a test.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-14 | drafted | Census at `57809ef1`: 18 dead helpers over 21 support modules; probe written. |
