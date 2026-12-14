"""TODO138 item 19 diag: a bypassed dry run stays memoized.

`test_declared_row_is_what_prunes_the_coordinate` (``test_dry_run_gate_lock.py``)
unregisters the void row and patches ``_dry_run_trainable`` to accept, proving
the coordinate then composes. Its ``finally`` restored the row, the patch and
the search-space rejection cache — but not `compose._compose_configs_cached`,
the LRU that memoizes built configs *by structure*. The bypassed build stayed
in it, so the next test in the same process composed the void coordinate from
the cached result and never re-ran the gate: ``DID NOT RAISE
StructuralVoidError``. Every lock that composes after it silently passes.

The sequence below is the mechanism, independent of the test: build under the
gate off, restore the gate, compose again. The second compose answers from the
memo (defect); clearing the LRU makes the gate run again (fix). It informed
the ``finally`` cleanup in that test, and it is the reason the memo key cannot
be trusted across a gate change.

Measured regime: this box, ~4 s, no CUDA need.
"""

from __future__ import annotations

from computronium.experiment.kernel import compose as compose_module
from computronium.experiment.kernel.compose import compose_cell_system
from computronium.experiment.kernel.evaluate import task_shape
from computronium.experiment.schema import Coordinate


def _compose_void() -> str:
    coordinate = Coordinate(
        substrate="digital",
        geometry="conv",
        dynamics="instantaneous",
        plasticity="null",
        credit="random_projections",
        update="adam",
        params={},
    )
    shape = task_shape("digits")
    try:
        compose_cell_system(
            coordinate=coordinate,
            geometry={},
            input_shape=shape.input_shape,
            output_dim=shape.output_dim,
            param_budget=50000,
        )
    except Exception as exc:  # ruff: ignore[blind-except]  (the name is the measurement)
        return f"{type(exc).__name__}"
    return "composed (no raise)"


def main() -> None:
    from computronium.experiment.schema.seed_registries import CONSTRAINTS_REGISTRY

    row = "random_projections_layered_geometry"
    print("declared, gate on:", _compose_void())

    spec = CONSTRAINTS_REGISTRY[row]
    original = compose_module._dry_run_trainable
    CONSTRAINTS_REGISTRY.unregister(row)
    try:
        compose_module._dry_run_trainable = lambda *a, **k: (True, "bypassed")
        print("row dropped, gate off, built and memoized:", _compose_void())
    finally:
        compose_module._dry_run_trainable = original
        CONSTRAINTS_REGISTRY.register(spec)

    print("row restored, gate restored, still memoized:", _compose_void())
    compose_module._compose_configs_cached.cache_clear()
    print("after clearing the LRU:", _compose_void())


if __name__ == "__main__":
    main()
