"""TODO137 Phase 35 diag: _extract_layers duplication + bound-trio gate probe.

``_extract_layers`` is the same one-line ``return linear_views(geometry)``
method copied into nine backend classes. The bound trio
(FastWeight/PCALM/TileMesh via ``_BoundSystemBackend``) defines no
``forward``: ``finish_with_backend`` attaches them without the parity
gate (their harness arms work), but the experiment evaluate gate
calls ``backend.forward(probe_x)`` polymorphically — missing method
means detach-to-reference there, the same gap Phase 8 fixed for SNN.
After: ``_extract_layers`` copies deleted (call sites use
``linear_views`` directly); ``_BoundSystemBackend.forward`` delegates
to the bound system's forward, returning ``(logits, [])``.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"


def main() -> None:
    copies = 0
    for f in sorted(ACC.glob("*.py")):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_extract_layers":
                copies += 1
                print(f"_extract_layers: {f.name}:{node.lineno}")
    print(f"total copies: {copies}")

    import torch

    from computronium.acceleration.bound_backends import (
        FastWeightKernelBackend,
        PCALMKernelBackend,
        TileMeshKernelBackend,
    )

    for cls in (FastWeightKernelBackend, PCALMKernelBackend, TileMeshKernelBackend):
        print(f"{cls.__name__}.forward: {hasattr(cls, 'forward')}")

    for name in ("tile", "pcalm", "fast_weight"):
        module = importlib.import_module(f"computronium.algorithms.{name}.factory")
        factory = next(
            v
            for k, v in vars(module).items()
            if k.startswith("create_") and k.endswith("_mlp")
        )
        system = factory(
            input_dim=8, hidden_dims=(16,), output_dim=4, backend="reference"
        )
        fwd = system.forward(torch.randn(2, 8))
        print(f"{name}: system.forward -> {type(fwd).__name__}")


if __name__ == "__main__":
    main()
