# TODO146 — a refused box is not a live failure

## Why

`TODO145.md` closed the legal coverage gap and made a failure cluster with a
later ok row read as resolved history. The final failure map still reads
**739 live clusters** and the report finding names the largest:
`geometry × task shape disagreement` — an illegal constraint refusal.

A refusal is a box statement, never a verdict on a mechanism
(`AGENTS.experimenting.md`). Of the 739 live clusters:

- **720 are illegal** under the current legality code. Their rows are
  expected refusals or stale illegal errors; the largest cause is the
  geometry × task shape constraint.
- **19 are legal.** Causes: `instrument` 11 (the memristor
  `dynamics=lazy` cluster has 7 rows), `illegal` 3, `timeout` 3 and
  `numerical` 2.
  - 7 are legal coverage pairs, already measured at both seeds, whose
    later repeat attempt was killed (`instrument`, including the
    memristor lazy cluster).
  - 12 are legal search / parameter-variant clusters outside the
    every-option catalogue.

The report's failure view therefore presented expected illegal boxes as
live failures. The next round needs a live list that names only legal
clusters; the illegal entries stay in the map as history.

**Status: closed 2026-12-16.** Successor to `TODO145.md`.

## Done when

- [x] A failure cluster carries a `state`: `live` (legal, no later ok
      row), `resolved` (same task/system has a later ok row), or
      `expected` (illegal under current legality). The map sorts live
      first; expected and resolved history follow. Lock:
      `test_an_illegal_failure_cluster_is_expected.py` plus the existing
      `test_a_resolved_failure_cluster_is_history.py`.
- [x] The report findings count only `live` legal clusters. With the
      current store the finding reads `19 live failure cluster(s);
      largest: instrument`, not `739 live failure cluster(s); largest:
      geometry × task shape disagreement`.
- [x] Markdown and both HTML views name the cluster state: static HTML
      carries a `state` column, and markdown labels non-live states.
      Lock: `test_the_report_names_an_expected_cluster`.
- [x] `AGENTS.experimenting.md` names the expected illegal rule beside
      the resolved-cluster rule.
- [x] Probe `scripts/probes/todo146_failure_state_census.py` reads the
      store with the live report views: 1,037 clusters = 720 expected,
      298 resolved, 19 live; live causes instrument 11, illegal 3,
      timeout 3, numerical 2; log
      `logs/todo146_failure_state_census.log`.
- [x] Focused measure tests, `ruff format`, `ruff check` and `pyright`
      on the changed files are green.

## Audit (2026-12-16 at `52f5b743`)

`scripts/probes/todo146_failure_state_census.py` before the code change
reads the map's `resolved` field with the `TODO145` probe: 1,037 clusters,
298 resolved, 739 live; coverage gate PASS at 1,594 measured legal pairs.
The 720 illegal live clusters are the same rows the `TODO145` probe counts
outside the legal list; the 19 legal live clusters are the legal failed
attempts without a later ok row.

| # | instrument | what the code does | evidence | consequence |
|---|---|---|---|---|
| 1 | failure map | a cluster's live flag ignores legality | `measure/report.py:336-393` | expected illegal refusals count as live failures |
| 2 | findings | count every non-resolved cluster | `measure/report.py:590-595` | the finding's largest cause is an illegal refusal |
| 3 | report views | markdown names only `resolved`; static HTML has no state column | `measure/report.py:653-665`, `:813-825` | a reader cannot see expected vs live in a snapshot |
| 4 | docs | methodology names resolved clusters, not expected illegal boxes | `AGENTS.experimenting.md:240-243` | the refused-box rule is missing at the report |

## Design decisions (binding for this plan)

- **A failure cluster names one state.** `live` is a legal failed cluster
  without a later ok row; `resolved` is a cluster with a later ok row for
  the same task/system (TODO145); `expected` is an illegal system under
  the current legality code. An illegal refusal is a box statement, not a
  live failure.
- **The coverage entry is the legality source.** A cluster that matches an
  every-option entry takes the entry's `legal` flag. A cluster outside
  the catalogue (search / parameter variants) asks `refusal_for` on its
  own coordinate. No second legality table is stored.
- **Only live legal clusters enter findings.** Illegal expected clusters
  stay in the failure map and the failures view; the largest live cause
  is read after legality filtering. A cluster with a later ok row stays
  `resolved` even if its pair is illegal.
- **Live clusters sort first.** Within a state, clusters sort by count
  and identity; history is not shown ahead of a live failure.
- **No new primitive, task family or knob sweep.** The code reads the
  existing rows; the 19 live clusters are existing legal experiments.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | census | the map reads 739 live clusters, 720 of them illegal | probe `scripts/probes/todo146_failure_state_census.py`; log `logs/todo146_failure_state_census.log` |
| 2 | failure-map state | legality is absent from a cluster | `_failure_map` takes coverage entries, marks `live` / `resolved` / `expected`, and asks `refusal_for` only for unmatched systems; lock `test_an_illegal_failure_cluster_is_expected.py` and updated `test_a_resolved_failure_cluster_is_history.py` |
| 3 | findings | findings count every non-resolved cluster | count only `state == "live"`; final finding reads `19 live failure cluster(s); largest: instrument` |
| 4 | report views | markdown labels only resolved; static HTML has no state | markdown labels `resolved`/`expected`; static HTML adds a `state` column; live failures page reads `state`; lock `test_the_report_names_an_expected_cluster` |
| 5 | docs | methodology lacks the expected illegal rule | add it to `AGENTS.experimenting.md` beside the resolved-cluster rule |
| 6 | close-out | probe and tests must lock the new state | final probe: 1,037 clusters = 720 expected, 298 resolved, 19 live; live causes instrument 11, illegal 3, timeout 3, numerical 2; focused locks green |

## Non-goals (closed — do not re-litigate)

- No gate change: the coverage gate still reads legal pairs and stays
  PASS at 1,594 measured; illegal pairs stay outside the legal list.
- No retry of the 19 live legal clusters in this plan: they are named for
  the next round, including the memristor lazy repeat kills and the old
  search parameter failures.
- No re-verdict of the 56-row legality drift or the 8 illegal-but-measured
  rows: `TODO128` R3 owns them.
- No deletion of historical rows or clusters: `expected` and `resolved`
  stay in the map.
- No new primitive, task family or knob sweep.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | drafted | At `52f5b743`, probe reads 1,037 clusters = 298 resolved / 739 live; 720 live clusters illegal, 19 legal (instrument 11, illegal 3, timeout 3, numerical 2); findings name 739 live, largest geometry × task shape disagreement. |
| 2026-12-16 | failure-map state + findings + views | `_failure_map` takes coverage entries; states `live` / `resolved` / `expected`; unmatched systems use `refusal_for`; findings count live only; final finding reads `19 live failure cluster(s); largest: instrument`; markdown, static HTML and live HTML name state. Locks: `test_a_resolved_failure_cluster_is_history.py` + `test_an_illegal_failure_cluster_is_expected.py` + dashboard/stale-test locks 11 passed; `ruff format`, `ruff check` and `pyright` clean on changed files. |
| 2026-12-16 | docs + census | `AGENTS.experimenting.md` names expected illegal clusters; `scripts/probes/todo146_failure_state_census.py` reads 1,037 clusters = 720 expected, 298 resolved, 19 live; live causes instrument 11, illegal 3, timeout 3, numerical 2; log `logs/todo146_failure_state_census.log`. |

## Remaining work

None for TODO146: the failure map separates 720 expected illegal
clusters, 298 resolved history and 19 live legal clusters; findings count
only the 19 live. The next round reads those 19 live clusters first: the
memristor lazy repeat kills (instrument, 7 rows), the other legal
coverage repeat kills (6 instrument rows), and the 12 old search /
parameter-variant failures (instrument 4, illegal 3, timeout 3,
numerical 2).
