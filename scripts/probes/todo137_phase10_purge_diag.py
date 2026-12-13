"""TODO137 Phase 10 purge diagnostic: wire-in or delete, nothing kept.

Phase 9 locked the unreachable refusals in place; Phase 10 deletes them
instead. This probe verifies the deletions (modules and classes absent,
no ``get_algorithm_kernels`` compat shim), reprints the dispatch arm
table, and compares the rewired harness kernel steps (dfa/tp/tile now
attach the bound backend to the reference-built system) against their
reference steps on the algorithms' own cases.

Measured 2026-12-13: ``contrastive_kernels`` and ``dfa_kernels`` modules
absent; ``TileKernelBackend``/``TileShardedBackend`` gone from
``tile_kernels`` (launchers remain as the tile family's compile surface);
``O1MemoryEPv2KernelBackend`` gone from ``mep_kernels``; all 13 armed
coordinates still resolve. Harness steps: tp and tile kernel dicts are
exactly the reference dicts; dfa kernel reports the bound FA backend's
``{loss, accuracy}`` (free loss 1.5287, acc 0.5) against the reference's
pipeline dict (nudged loss 1.4295, acc 0.5) — same step, different
metrics surface, as the deleted standalone DFA backend also reported.

Run: uv run python scripts/probes/todo137_phase10_purge_diag.py
"""

from __future__ import annotations

import importlib
import importlib.util

from computronium.acceleration import coordinate as coord
from computronium.acceleration.coordinate import DispatchKey, select_backend_class

_GONE_MODULES = (
    "computronium.acceleration.contrastive_kernels",
    "computronium.acceleration.dfa_kernels",
)
_GONE_ATTRS = (
    ("computronium.acceleration", "get_algorithm_kernels"),
    ("computronium.acceleration.tile_kernels", "TileKernelBackend"),
    ("computronium.acceleration.tile_kernels", "TileShardedBackend"),
    ("computronium.acceleration.mep_kernels", "O1MemoryEPv2KernelBackend"),
)


def _key(
    dynamics: str,
    credit: str,
    *,
    geometry: str = "feedforward",
    plasticity: str = "null",
) -> DispatchKey:
    return (geometry, dynamics, credit, "euclidean", plasticity)


_ARMED_KEYS: dict[str, DispatchKey] = {
    "eqprop": _key("energy_minimization", "thermodynamic_contrast"),
    "pc": _key("predictive_settling", "local_goodness"),
    "fa (DFA coordinate)": _key("instantaneous", "random_projections"),
    "snn": _key("spike_integration", "temporal_trace"),
    "ff": _key("instantaneous", "local_goodness"),
    "pepita": _key("instantaneous", "pepita"),
    "tp": _key("predictive_settling", "target_inversion"),
    "pcalm": _key("pc_alm", "pc_alm"),
    "tile": _key("instantaneous", "gradient", geometry="tile_mesh"),
    "fast_weight": _key("instantaneous", "gradient", plasticity="fast_weights"),
    "backprop": _key("instantaneous", "gradient"),
    "mep": _key("instantaneous", "gradient", plasticity="routing"),
    "hebbian": _key("instantaneous", "temporal_trace"),
}


def _absences() -> None:
    for module in _GONE_MODULES:
        print(
            f"module {module}: {'absent' if importlib.util.find_spec(module) is None else 'PRESENT'}"
        )
    for module, attr in _GONE_ATTRS:
        mod = importlib.import_module(module)
        print(f"{module}.{attr}: {'absent' if not hasattr(mod, attr) else 'PRESENT'}")
    print(
        f"coordinate._variant: {'absent' if not hasattr(coord, '_variant') else 'PRESENT'}"
    )


def _arms() -> None:
    for label, key in _ARMED_KEYS.items():
        cls = select_backend_class(key)
        print(f"arm {label}: {cls.__name__ if cls else None}")


def _harness_steps() -> None:
    from computronium.algorithms.dfa import kernel as dfa_kernel
    from computronium.algorithms.dfa import reference as dfa_ref
    from computronium.algorithms.dfa.cases import make_case as dfa_case
    from computronium.algorithms.tile import kernel as tile_kernel
    from computronium.algorithms.tile import reference as tile_ref
    from computronium.algorithms.tile.cases import make_case as tile_case
    from computronium.algorithms.tp import kernel as tp_kernel
    from computronium.algorithms.tp import reference as tp_ref
    from computronium.algorithms.tp.cases import make_case as tp_case

    for label, kernel_step, ref_step, make in (
        ("dfa", dfa_kernel.step, dfa_ref.step, dfa_case),
        ("tp", tp_kernel.step, tp_ref.step, tp_case),
        ("tile", tile_kernel.step, tile_ref.step, tile_case),
    ):
        kernel_metrics = kernel_step(make())
        ref_metrics = ref_step(make())
        print(f"{label} kernel: {kernel_metrics}")
        print(f"{label} reference: {ref_metrics}")
        print(f"{label} dicts equal: {kernel_metrics == ref_metrics}")


def main() -> None:
    _absences()
    _arms()
    _harness_steps()


if __name__ == "__main__":
    main()
