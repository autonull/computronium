"""Lock: the RunSpec builder's own example builds a run spec.

``RunSpec.policy`` was archived with the SEC loop, and the builder kept
setting it: every ``build()`` raised ``ValidationError`` for an extra field,
so the fluent API could not produce a spec at all.
"""

from __future__ import annotations

from computronium.experiment.schema.builder import RunSpecBuilder


def test_the_builders_example_builds() -> None:
    spec = (
        RunSpecBuilder()
        .task("mnist")
        .fidelity("L1")
        .seeds(3)
        .epochs(10)
        .objectives("validation_accuracy", "walltime_total")
        .axis("credit", ["gradient", "thermodynamic_contrast", "random_projections"])
        .axis("plasticity", ["null", "routing"])
        .build()
    )

    assert spec.task == "mnist"
    assert spec.fidelity == "L1"
    assert spec.n_seeds == 3
    assert spec.objectives == ("validation_accuracy", "walltime_total")
