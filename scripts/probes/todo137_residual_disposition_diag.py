"""TODO137 Phase 9 residual-disposition diagnostic.

The three momentum refusals with no reachable cell (legacy Tile backend,
contrastive variants, armless DFA/O1) are measured here rather than left
as prose: which backend each dispatch arm selects, whether any contrastive
class exposes an attach surface, and how the legacy Tile seam behaves
bound and unbound.

Measured 2026-12-13: before, the legacy Tile backend raised AttributeError
on an unbound ``train_step`` (``_tile_algo`` never initialized) and on a
bound ``update_weights`` (its delegate ``apply_weight_updates`` exists
nowhere in the tree). After: unbound calls raise RuntimeError, bound
``update_weights`` applies ``lr * grad`` by parameter name and refuses
unknown names atomically, raw (no buffering — no momentum declaration).
Arm table (13 coordinates): eqprop/pc/fa/snn/ff/pepita/tp/pcalm/tile/
fast_weight/backprop/mep/hebbian — DFA's coordinate resolves to the FA
arm, tile_mesh to the bound TileMesh arm; no arm selects DFAKernelBackend,
O1MemoryEPv2KernelBackend, or TileKernelBackend. All ten contrastive
classes: no ``bind_system``, no ``train_step``, no ``supports_momentum``.
Locks: ``test_kernel_momentum_lock.py`` (Phase 9 disposition tests).

Run: uv run python scripts/probes/todo137_residual_disposition_diag.py
"""

from __future__ import annotations

import torch

from computronium.acceleration.contrastive_kernels import get_contrastive_kernels
from computronium.acceleration.coordinate import DispatchKey, select_backend_class
from computronium.acceleration.tile_kernels import TileKernelBackend
from computronium.core.local_learning.builder import TileAlgorithm, TileAlgorithmConfig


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


def _arms() -> None:
    for label, key in _ARMED_KEYS.items():
        cls = select_backend_class(key)
        print(f"arm {label}: {cls.__name__ if cls else None}")
    for label in ("fa (DFA coordinate)", "tile"):
        sibling = select_backend_class(_ARMED_KEYS[label], variant="contrastive")
        print(f"variant=contrastive {label}: {sibling.__name__ if sibling else None}")


def _contrastive() -> None:
    attachable = [
        name
        for name, cls in sorted(get_contrastive_kernels().items())
        if hasattr(cls, "bind_system") or hasattr(cls, "train_step")
    ]
    declared = [
        name
        for name, cls in sorted(get_contrastive_kernels().items())
        if getattr(cls, "supports_momentum", False)
    ]
    print(f"contrastive classes: {len(get_contrastive_kernels())}")
    print(f"contrastive attachable: {attachable}")
    print(f"contrastive momentum-declaring: {declared}")


def _tile_seam() -> None:
    backend = TileKernelBackend()
    for label, call in (
        (
            "unbound train_step",
            lambda: backend.train_step(
                torch.zeros(2, 4), torch.zeros(2, dtype=torch.long)
            ),
        ),
        (
            "unbound update_weights",
            lambda: backend.update_weights({"W_in.weight": torch.zeros(1)}, 0.1),
        ),
    ):
        try:
            call()
            print(f"tile {label}: no refusal")
        except Exception as exc:
            print(f"tile {label}: {type(exc).__name__}: {exc}")

    algo = TileAlgorithm(
        TileAlgorithmConfig(
            input_dim=4,
            output_dim=2,
            neurons_per_tile=2,
            tiles_per_layer=1,
            num_hidden_layers=1,
        )
    )
    backend.set_model_ref(algo)
    before = algo.W_in.weight.detach().clone()
    grad = torch.full_like(before, 0.25)
    backend.update_weights({"W_in.weight": grad}, 0.1)
    moved = (before - algo.W_in.weight.detach()).abs().max().item()
    print(f"tile bound update_weights: max moved {moved:.4f} (expect 0.0250)")
    try:
        backend.update_weights(
            {"W_in.weight": grad, "tiles.layer0.tile0.weight": grad}, 0.1
        )
        print("tile unknown-name: no refusal")
    except KeyError as exc:
        print(f"tile unknown-name: KeyError: {exc}")
    unchanged = torch.equal(algo.W_in.weight.detach(), before - 0.1 * grad)
    print(f"tile unknown-name refusal atomic: {unchanged}")


def main() -> None:
    _arms()
    _contrastive()
    _tile_seam()


if __name__ == "__main__":
    main()
