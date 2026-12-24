"""TODO161/166 — the tile input-tile ceiling.

``dvs_gestures`` (input_dim 40960) at the default ``neurons_per_tile=8``
creates 5120 input tiles for ``geometry=tile`` and hung at composition time
despite passing the task-shape checks. The ceiling is now checked in
``SystemConfig.validate()``, so the declared space refuses the box instead
of the composer failing mid-run.
"""

from __future__ import annotations

from computronium.measure.systems import coordinate_for, refusal_for

_TILE = {
    "substrate": "digital",
    "geometry": "tile",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "gradient",
    "update": "euclidean",
}


def test_the_dvs_tile_input_ceiling_is_refused() -> None:
    coordinate = coordinate_for(_TILE, "dvs_gestures", device="cpu")

    refusal = refusal_for(coordinate, "dvs_gestures", device="cpu")

    assert refusal is not None
    assert "5120 input tiles" in refusal
    assert "ceiling of 200" in refusal


def test_a_small_input_task_stays_legal_for_tile() -> None:
    coordinate = coordinate_for(_TILE, "digits", device="cpu")

    assert refusal_for(coordinate, "digits", device="cpu") is None


def test_input_compression_brings_the_event_stream_under_the_ceiling() -> None:
    coordinate = coordinate_for(_TILE, "dvs_gestures", device="cpu")
    coordinate.params["geometry.input_compression"] = 1024

    assert refusal_for(coordinate, "dvs_gestures", device="cpu") is None
