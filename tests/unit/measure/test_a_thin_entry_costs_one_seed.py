"""A thin entry is asked for the seed it lacks, not for the pair again.

The short stage's pool is seeds 0 and 1. An entry that already holds seed 0
reached two distinct seeds only by running seed 0 a second time — one row
that cannot change the classification. The thin block is 645 entries, so the
re-run alone is 645 rows: one seed per thin entry, and no duplicate.
"""

from __future__ import annotations

from computronium.measure.loop import _choose_pass

THIN = {"task": "xor", "seeds": [0]}
STARTUP = {"task": "xor", "seeds": []}
HOLDING_BOTH = {"task": "xor", "seeds": [0, 1]}


def test_a_thin_entry_costs_one_row_at_the_seed_it_lacks() -> None:
    assert _choose_pass([(THIN, "short")], "short", 2) == [(THIN, (1,))]


def test_an_unmeasured_entry_starts_at_seed_zero() -> None:
    assert _choose_pass([(STARTUP, "startup")], "startup", 4) == [(STARTUP, (0,))]


def test_an_entry_holding_the_whole_pool_spends_nothing() -> None:
    assert _choose_pass([(HOLDING_BOTH, "short")], "short", 4) == []


def test_the_budget_truncates_by_rows_not_by_entries() -> None:
    second = {"task": "xor", "seeds": [0]}
    chosen = _choose_pass([(THIN, "short"), (second, "short")], "short", 1)
    assert sum(len(seeds) for _, seeds in chosen) == 1
