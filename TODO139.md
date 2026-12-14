# TODO139 — dead private helpers: ten top-level defs with no caller

## Why

TODO138 closed on 2026-12-14 with its release gate green. Its audits walked
`__all__` names (item 7), kernel classes (item 1) and the API docs (items
16–17), not private top-level definitions. A census of those finds ten whose name
has no reference outside its own definition: no caller, no test, no probe, no
`__all__` entry, no string. Each is a callee whose caller an earlier purge
deleted, left behind because no census counted it.

**Status: closed (2026-12-14).** Successor to `TODO138.md`. Ten of ten
items deleted in `404b1272`; the census reads zero.

## Done when

- [x] The ten items are deleted (or closed with a recorded reason they are
      vestigial): all ten deleted in `404b1272`.
- [x] The census probe reports zero zero-ref private top-level defs
      (`logs/todo139_dead_privates_census.log`: 0 of 970).
- [x] Gate battery green on the final tree (`logs/todo139_gates.log`):
      static PASS, base 2451 passed / 285 skipped, full PASS (property 2208
      passed / 30 deselected; rest; serial), measure PASS with coverage
      held at 26085 / 37660 against floor 25947.

## Audit

Probe `scripts/probes/todo139_dead_privates_diag.py` walks every AST body in
`computronium/**/*.py`, counts each `_`-prefixed top-level def/class name's
literal occurrences across `computronium/`, `tests/`, `scripts/`, `docs/` and
`configs/`, and reports the names with zero references outside their own
definition. `docs/archive/` and `docs/pilot/` are records of past plans, not
callers, so they are excluded. Measured 2026-12-14 at `5df2c82f`:
**10 zero-ref defs of 980 private top-level defs** (`logs/todo139_dead_privates_census.log`).
Three further private defs are not items because they have callers outside the
product: `_task_shape` (2 test refs), `_void_pass` (2 probe refs), `_logits`
(3 probe refs).

| # | item | site | caller history | resolution |
|---|---|---|---|---|
| 1 | `_infer_model_device` | `core/profiling.py:155` | the CPU-only caller it served was deleted | delete |
| 2 | `_HasTrainStep` | `core/training_mixin.py:26` | a Protocol only its own `runtime_checkable` comment knew; carries `# ruff: ignore[unused-private-protocol]` | delete with the ignore |
| 3 | `_make_benchmark` | `evaluation/benchmarks.py:65` | the evaluation registry builds benchmarks by class now | delete |
| 4 | `_finite` | `experiment/kernel/_metrics.py:121` | `_validate_metrics_finite` (`evaluate.py:1272`) is the live check | delete |
| 5 | `_allowed_keys` | `experiment/kernel/compose.py:530` | one-line wrapper over `allowed_geometry_keys`; call sites use the public helper | delete |
| 6 | `_token_capability_rule` | `experiment/kernel/search_space.py:373` | added by `f91d44ce`, its caller deleted by `ad3126f5` | delete |
| 7 | `_generate_task_id` | `experiment/learning/benchmark.py:108` | the id scheme moved to the batch writer | delete |
| 8 | `_ExprBase` | `experiment/legality/dsl.py:25` | a marker class no expression subclasses (`@dataclass` types carry the marker field instead) | delete |
| 9 | `_eval_binary` | `experiment/legality/dsl.py:880` | the legality evaluator dispatches through its own op table | delete |
| 10 | `_train_model_sn` | `validation/tracks/core_tracks.py:85` | the track registry's own trainer replaced it; `docs/archive/TODO8.md:130` already records it as "deleted" — the claim was false | delete |

## Non-goals (closed — do not re-litigate)

- Probe/test-only private defs stay: a probe is recorded evidence, and a test
  that calls a helper is a caller.
- Deleting more private defs to hit a number: the census is the ruler, not a
  target.
- Not the stale operator docs found by the same audit (72 references over six
  live pages: `cli_reference.md` claims an auto-generation no script performs
  and lists six deleted subcommands; `DEMO.md`/`preliminary_testing.md` run the
  deleted `experiment_shallow.sh`; `COMPATIBILITY.md` still lists duckdb as a
  core dependency; the generated `index.md` carries 15). That is the successor's
  premise, not this purge's.

### Successor premise (not this file)

The same audit censused the live docs against `comp --help`, which now lists
`measure|fix|report|doctor|search|loop|node` (`report` takes `--batch` /
`--results-dir`, not `--store`). 72 references over six live pages name the
retired store surface:

| page | refs | contradiction |
|---|---|---|
| `docs/cli_reference.md` | 28 | claims "auto-generated from `comp --help`" — no script generates it — and documents `comp run/status/demo/coverage/dashboard` |
| `docs/index.md` (generated) | 15 | `comp demo/run/dashboard --store`; links `tests/acceptance/test_demo_script.py`, which is absent |
| `docs/preliminary_testing.md` | 13 | `./experiment_shallow.sh` (absent) as the primary procedure |
| `docs/COMPATIBILITY.md` | 10 | duckdb as a core dependency (removed from `pyproject.toml`); `comp demo --store` |
| `docs/DEMO.md` | 5 | `comp demo/status/report --store` |
| `docs/readme/neutral-evaluation.md` | 1 | `--store` |

A new plan starts from this table; do not append docs work here.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-14 | drafted | Census at `5df2c82f`: 10 zero-ref private top-level defs; probe written. |
| 2026-12-14 | P1 | `404b1272`: all ten deleted; ruff removed the 12 imports the defs were the only users of, and the orphan comment above `_ExprBase`. Census 0 of 970. Affected tier 1579 passed. Release gate: static PASS; base 2451 passed / 285 skipped; full PASS (property 2208 / 30 deselected, rest, serial); measure PASS (coverage held 26085 / 37660, floor 25947; audit; build; docs). |
| 2026-12-14 | closed | No open items. The docs-truth table above is the successor's premise; a new item here means a new audit found evidence. |
