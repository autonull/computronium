"""TODO156 — the remaining three legality ceilings.

The three live legal failure clusters were measured knob overshoots:
a recurrent init scale, a graph spike raster and an OrthoAdam matrix
displacement. Each ceiling refuses its box at compose time, while the
measured control from the same probe still composes.
"""

from __future__ import annotations

from dataclasses import replace
from typing import cast

from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.measure.systems import coordinate_for, refusal_for
from computronium.ontology.system import (
    GEOMETRY_INIT_GAIN_CEILING,
    GRAPH_SPIKE_RASTER_CEILING,
    ORTHO_ADAM_DISPLACEMENT_CEILING,
    RECURRENT_INIT_GAIN_CEILING,
)
from computronium.ontology.update import ParameterUpdateConfig


def _char_ngram_recurrent() -> Coordinate:
    axes = {
        **DEFAULT_AXES,
        "geometry": "recurrent",
        "credit": "temporal_trace",
        "plasticity": "temporal_psi",
        "update": "cascade_synapse",
    }
    return coordinate_for(axes, "char_ngram", device="cpu")


def _char_ngram_ortho_adam() -> Coordinate:
    axes = {
        **DEFAULT_AXES,
        "geometry": "feedforward",
        "credit": "local_supervision",
        "update": "ortho_adam",
    }
    return coordinate_for(axes, "char_ngram", device="cpu")


def _pubmed_spike() -> Coordinate:
    axes = {
        **DEFAULT_AXES,
        "geometry": "graph",
        "dynamics": "spike_integration",
        "credit": "target_inversion",
    }
    return coordinate_for(axes, "pubmed", device="cpu")


def test_a_recurrent_init_above_the_depth_ceiling_is_refused() -> None:
    coordinate = _char_ngram_recurrent()
    coordinate = replace(
        coordinate,
        params={
            **coordinate.params,
            "geometry.hidden_dim": 582,
            "geometry.num_layers": 9,
            "geometry.init_scale": 2.098,
        },
    )

    refusal = refusal_for(coordinate, "char_ngram", device="cpu")

    assert refusal is not None
    assert "stability ceiling" in refusal
    assert "init_scale" in refusal


def test_the_recurrent_init_control_composes() -> None:
    coordinate = _char_ngram_recurrent()
    coordinate = replace(
        coordinate,
        params={
            **coordinate.params,
            "geometry.hidden_dim": 582,
            "geometry.num_layers": 9,
            "geometry.init_scale": 0.1,
        },
    )

    assert refusal_for(coordinate, "char_ngram", device="cpu") is None


def test_a_recurrent_init_above_the_width_ceiling_is_refused() -> None:
    coordinate = _char_ngram_recurrent()
    coordinate = replace(
        coordinate,
        params={
            **coordinate.params,
            "geometry.hidden_dim": 582,
            "geometry.num_layers": 1,
            "geometry.init_scale": 2.098,
        },
    )

    refusal = refusal_for(coordinate, "char_ngram", device="cpu")

    assert refusal is not None
    assert "recurrent spectral gain" in refusal
    assert "stability ceiling" in refusal


def test_an_ortho_adam_displacement_above_the_ceiling_is_refused() -> None:
    coordinate = _char_ngram_ortho_adam()
    coordinate = replace(
        coordinate,
        params={
            **coordinate.params,
            "geometry.hidden_dim": 1840,
            "geometry.num_layers": 11,
            "update.ortho_lr": 0.5916,
        },
    )

    refusal = refusal_for(coordinate, "char_ngram", device="cpu")

    assert refusal is not None
    assert "displacement ceiling" in refusal
    assert "ortho_lr" in refusal


def test_the_ortho_adam_control_composes() -> None:
    coordinate = _char_ngram_ortho_adam()
    coordinate = replace(
        coordinate,
        params={
            **coordinate.params,
            "geometry.hidden_dim": 1840,
            "geometry.num_layers": 11,
            "update.ortho_lr": 0.003,
        },
    )

    assert refusal_for(coordinate, "char_ngram", device="cpu") is None


def test_the_ortho_adam_search_domain_stays_under_the_ceiling() -> None:
    params = cast(
        "dict[str, dict[str, object]]", ParameterUpdateConfig.hyperparameters()
    )
    domain = cast("tuple[float, float, str]", params["ortho_lr"]["domain"])

    assert domain[1] < ORTHO_ADAM_DISPLACEMENT_CEILING


def test_a_graph_spike_raster_above_the_ceiling_is_refused() -> None:
    coordinate = _pubmed_spike()
    coordinate = replace(
        coordinate,
        params={
            **coordinate.params,
            "geometry.hidden_dim": 1509,
            "geometry.num_layers": 11,
            "dynamics.max_steps": 116,
        },
    )

    refusal = refusal_for(coordinate, "pubmed", device="cpu")

    assert refusal is not None
    assert "memory ceiling" in refusal
    assert "raster" in refusal


def test_the_graph_spike_base_box_composes() -> None:
    assert refusal_for(_pubmed_spike(), "pubmed", device="cpu") is None
    assert GRAPH_SPIKE_RASTER_CEILING >= 19717 * (64 * 2 + 3) * 30


def test_the_three_ceilings_sit_above_their_controls() -> None:
    assert GEOMETRY_INIT_GAIN_CEILING > 1.0
    assert RECURRENT_INIT_GAIN_CEILING > 0.1 * 0.1 * (582**0.5)
    assert ORTHO_ADAM_DISPLACEMENT_CEILING > 0.003
