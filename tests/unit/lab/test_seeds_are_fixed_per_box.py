"""Lock V3: every box runs the same fixed replicate seeds."""

from __future__ import annotations

from computronium.lab.config import LabConfig
from computronium.lab.registration import MIN_SEEDS
from computronium.lab.space import SCREEN_SEEDS, seed_plan


def test_seeds_are_fixed_per_box() -> None:
    assert seed_plan(31, 5) == (0, 1, 2, 3, 4)
    assert seed_plan(31, 5) == seed_plan(31, 5)
    assert seed_plan(7, 5) == seed_plan(99, 5)


def test_confirmation_seeds_are_disjoint_and_follow_the_discovery_set() -> None:
    discovery = seed_plan(0, 5)
    confirmation = seed_plan(0, 5, confirmation=True)
    assert set(discovery) & set(confirmation) == set()
    assert confirmation == (5, 6, 7, 8, 9)


def test_a_screen_runs_fewer_seeds_than_a_claim() -> None:
    """A screen's two are the claim's first two; a claim still needs five."""
    assert SCREEN_SEEDS < MIN_SEEDS
    assert LabConfig().seeds == SCREEN_SEEDS
    assert seed_plan(0, SCREEN_SEEDS) == seed_plan(0, MIN_SEEDS)[:SCREEN_SEEDS]
