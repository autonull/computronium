"""The lab's space: one reference, one axis per move, matched seeds."""

from __future__ import annotations

from computronium.lab.space import AXES, Box, seed_plan, star


def test_star_starts_at_the_reference_and_moves_one_axis() -> None:
    reference = Box()
    boxes = star(
        reference,
        {
            "geometry": ["feedforward", "recurrent"],
            "credit": ["gradient", "target_inversion"],
        },
    )
    assert boxes[0] == reference
    moves = [
        [axis for axis in AXES if getattr(box, axis) != getattr(reference, axis)]
        for box in boxes[1:]
    ]
    assert all(len(difference) == 1 for difference in moves)
    assert len(boxes) == 3


def test_a_level_equal_to_the_reference_is_skipped_by_value() -> None:
    reference = Box(geometry="feedforward")
    boxes = star(reference, {"geometry": ["feedforward"]})
    assert boxes == [reference]


def test_matched_boxes_share_a_seed_and_confirmation_is_disjoint() -> None:
    first = seed_plan(11, 3)
    second = seed_plan(11, 3)
    confirmation = seed_plan(11, 3, confirmation=True)
    assert first == second
    assert len(set(first)) == 3
    assert set(first) & set(confirmation) == set()


def test_params_merge_and_change_the_identity() -> None:
    base = Box()
    moved = base.with_(params={"update.step_size": 0.1})
    assert moved.params_dict() == {"update.step_size": 0.1}
    assert moved.key() != base.key()
    assert Box().with_(params={"update.step_size": 0.1}).key() == moved.key()


def test_an_unknown_axis_is_refused() -> None:
    import pytest

    with pytest.raises(KeyError):
        Box().move("nonsense", "value")
