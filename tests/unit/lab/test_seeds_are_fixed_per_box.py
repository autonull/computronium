"""Lock V3: every box runs the same fixed replicate seeds."""

from __future__ import annotations

from computronium.lab.space import seed_plan


def test_seeds_are_fixed_per_box() -> None:
    assert seed_plan(31, 5) == (0, 1, 2, 3, 4)
    assert seed_plan(31, 5) == seed_plan(31, 5)
    assert seed_plan(7, 5) == seed_plan(99, 5)


def test_confirmation_seeds_are_disjoint_and_follow_the_discovery_set() -> None:
    discovery = seed_plan(0, 5)
    confirmation = seed_plan(0, 5, confirmation=True)
    assert set(discovery) & set(confirmation) == set()
    assert confirmation == (5, 6, 7, 8, 9)
