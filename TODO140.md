# TODO140 — the site cannot be rebuilt: the store prose froze it

## Why

TODO139 closed on 2026-12-14 and handed off the docs-truth table it found
(72 references over six live pages). The premise is worse than the table
says: `uv run python docs/build_site.py --check` dies with

    KeyError: "pipeline.md: unknown generated block 'store_method_count'"

`docs/slides/pipeline.md:24` still narrates "an append-only DuckDB ledger
through N store methods" — both retired by TODO135's store removal
(`5edd8b1c`), and the `gen:store_method_count` channel went with them. The
builder cannot run, so `docs/index.md` and `docs/index.html` have been
frozen since, and the generated twin still links `docs/DEMO.md` and a
`tests/acceptance/test_demo_script.py` that does not exist.

**Status: closed (2026-12-14).** Successor to `TODO139.md`. Items 1–8 are
executed in `cb2a90af`; the question was decided by the docs tier (100 s),
not the release pass (~20 min).

## Done when

- [x] `uv run python docs/build_site.py --check` exits 0.
- [x] The site is rebuilt from its sources: `docs/index.md` and
      `docs/index.html` are the generator's output, not a frozen twin.
      Both are gitignored artifacts; the tracked drift was the sources.
- [x] No live page or source names a subcommand `comp --help` lacks: the
      census reads empty (`logs/todo140_gates.log` before the stop, and the
      post-fix run).
- [x] Docs tier green on the final tree: the three builders' `--check`
      flags, `test_{readme_build,findings,identity_cards_drift}_lock.py`
      (8 passed in 9.2 s) and the static stage (107 passed); 100 s total.
      The release
      pass run before it was stopped had already passed static and base
      (2451 passed / 285 skipped) and property (2208 passed / 30
      deselected); its remaining test stages cannot be reached by a docs
      change, so the docs tier decides the question (`AGENTS.testing.md`).

## Audit (2026-12-14, at `7158be3b`)

- Site build: exit 1, `KeyError` above (`logs/todo140_site_check.log`).
- Stale-token census (`comp <deleted>|--store|experiment_shallow|duckdb`)
  against the real dispatcher (`measure|fix|report|doctor|search|loop|node`;
  `report` takes `--batch`/`--results-dir`): live pages — `cli_reference.md`
  47, `index.md` 40 (generated), `preliminary_testing.md` 22,
  `COMPATIBILITY.md` 18, `DEMO.md` 13, `README.md` 5 (generated); sources —
  `cheatsheet/cheatsheet.txt` 22, `readme/{validation,stability-eval,`
  `neutral-evaluation,faq,evidence}.md` 1 each.
- `docs/cli_reference.md` says "Auto-generated from `comp --help` output":
  no script generates it (tree-wide grep), it is linked from nothing, and it
  documents 20 subcommands that no longer exist.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | `docs/slides/pipeline.md:24` | `gen:store_method_count` has no generator; the sentence names the retired DuckDB ledger | rewritten to the measure surface (ExperimentBatch header + append-only rows); the dead imports in its code sample replaced by the live `comp measure` line. Builder runs again. |
| 2 | site build | died at item 1, so the twin was frozen and drifted (link to the absent acceptance test) | rebuilt; `--check` exits 0. `docs/index.{md,html}` are gitignored artifacts; the tracked drift was the sources. |
| 3 | `cheatsheet_create.py` | three deleted surfaces: `experiment.evidence.store.RecordStore`, `experiment.execution.policy.POLICY_CATALOG`, `cli/__main__.py`; plus a domain map missing four domains and two stale labels | reflected from the live tables: `measure.batch.Result` fields replace store methods, `POLICIES_REGISTRY` specs replace the catalog, `measure.cli.COMMAND_HELP` replaces the AST parse; domain map completed; regenerated svg/txt/manifest (7 CLI rows); `--check` now validates the in-memory render and writes nothing (`c6645a0c`). |
| 4 | `cli_reference.md` | 47 refs, false generation claim, 20 phantom subcommands, unlinked | deleted; README's generated `gen:cli_table` is the reference. |
| 5 | `DEMO.md` | 13 refs; "executed by `tests/acceptance/test_demo_script.py`" names an absent test; the beats run the deleted lab CLI | archived to `docs/archive/20261214/`. |
| 6 | `preliminary_testing.md` | 22 refs; Phase-0 procedure built on the absent `experiment_shallow.sh` | archived to `docs/archive/20261214/`. |
| 7 | `COMPATIBILITY.md` | 18 refs: duckdb in the dependency table and the beat-0 probes, `comp demo --store` examples | archived to `docs/archive/20261214/` (an unlinked Phase-0 audit of the lab surface). |
| 8 | readme snippets | five single refs feed README's five (`comp conformance`, `comp gate breadth`, `comp run`, `comp benchmark`, `comp benchmark run`) | repointed to live checks (`comp doctor` + the capabilities lock test, the objective-breadth lock, `comp measure`, the breadth lock test); README rebuilt. |

## Non-goals (closed — do not re-litigate)

- No docs-claims lock: new machinery, not this pass (TODO138 non-goal).
  Corrections ride the pages they describe.
- Archives and pilot logs keep their text: a record of a past plan is not a
  live claim.
- `docs/build_site.py` and `docs/readme/build_readme.py` stay the two
  builders; no third generator enters to police prose.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-14 | drafted | Site check fails with the KeyError above; census written; 8 items. |

| 2026-12-14 | P1 | `cb2a90af`: items 1–8 executed. Site builder rewritten; cheatsheet generator reflected from live tables (`Result` fields, `POLICIES_REGISTRY`, `COMMAND_HELP`); svg/txt/panels regenerated; five readme snippets repointed, one unsupported row dropped; four unlinked lab pages archived, `cli_reference.md` deleted; README rebuilt. `build_site.py --check` 0; census empty; static PASS. |
| 2026-12-14 | close | Docs tier (`logs/todo140_docs_tier.log`): `build_site`/`build_readme`/`cheatsheet --check` (7.6 s) + three page locks (8 passed, 9.2 s); with static (107 passed) the whole verification is 100 s. The release pass was stopped after it passed static, base and property; no test stage it had left can be reached by a docs change. `AGENTS.testing.md` now states the docs tier (five tiers). |
| 2026-12-14 | P2 | `c6645a0c`: the docs tier surfaced a defect in its own tool — `cheatsheet_create.py --check` validated the SVG after writing all three artifacts, so a docs-tier run dirtied the tree and re-embedded HEAD. The check now returns before the writes; artifacts re-pinned to `659e46fe`. `build_site`/`build_readme`/`cheatsheet` checks green. |
