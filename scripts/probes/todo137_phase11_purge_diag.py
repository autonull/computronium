"""Phase 11 purge diag (TODO137): unbound backend modes + availability gating.

Before (HEAD): every dual-use backend exposes ``set_model_ref`` and its
unbound ``train_step`` trains a private stack; dispatch's
``resolve_available_rung`` compile-probes standalone triton launchers.

After: ``set_model_ref`` is gone, unbound/unaligned ``train_step`` raises
``RuntimeError``, and rung resolution is spec-declared (the attach parity
gate is the sole runtime arbiter). Bound factory cells are untouched.

Run: uv run python scripts/probes/todo137_phase11_purge_diag.py
"""

from __future__ import annotations

import torch

BACKENDS = (
    "computronium.acceleration.backprop_kernels:BackpropKernelBackend",
    "computronium.acceleration.fa_kernels:FAKernelBackend",
    "computronium.acceleration.ff_kernels:FFKernelBackend",
    "computronium.acceleration.ff_kernels:PEPITAKernelBackend",
    "computronium.acceleration.hebbian_kernels:HebbianKernelBackend",
    "computronium.acceleration.hebbian_kernels:ThreeFactorKernelBackend",
    "computronium.acceleration.mep_kernels:MEPKernelBackend",
    "computronium.acceleration.pc_kernels:PCKernelBackend",
    "computronium.acceleration.snn_kernels:SNNKernelBackend",
    "computronium.acceleration.tp_kernels:TPKernelBackend",
    "computronium.acceleration.eqprop_kernel_backend:EqPropKernelBackend",
)


def _load(spec: str):
    import importlib

    module_name, cls_name = spec.split(":")
    return getattr(importlib.import_module(module_name), cls_name, None)


def _unbound_train(cls) -> str:
    backend = cls()
    x = torch.randn(4, 6)
    y = torch.randint(0, 3, (4,))
    try:
        metrics = backend.train_step(x, y)
    except Exception as exc:  # ruff: ignore[blind-except] - diag reports the refusal verbatim
        return f"raises {type(exc).__name__}: {str(exc)[:80]}"
    return f"ran unbound -> {sorted(metrics)}"


def main() -> None:
    print("== set_model_ref / unbound train_step per backend")
    for spec in BACKENDS:
        cls = _load(spec)
        if cls is None:
            print(f"{spec}: class absent (deleted)")
            continue
        has = hasattr(cls, "set_model_ref")
        print(f"{cls.__name__}: set_model_ref={has} | {_unbound_train(cls)}")

    print("\n== availability gating in dispatch")
    import inspect

    from computronium.acceleration import dispatch

    fn = getattr(dispatch, "resolve_available_rung", None)
    if fn is None:
        print("resolve_available_rung: deleted (spec-declared selection)")
    else:
        src = inspect.getsource(fn)
        print(
            "resolve_available_rung probes triton_rung_available:",
            "triton_rung_available" in src,
        )
    print(
        "dispatch has _availability_family_from_spec:",
        hasattr(dispatch, "_availability_family_from_spec"),
    )

    print("\n== bound cell spot-check (backprop bound to a factory system)")
    from computronium.acceleration.coordinate import kernel_config_of
    from computronium.core.presets import create_backprop_mlp

    cls = _load(BACKENDS[0])
    system = create_backprop_mlp(8, (16,), 4, device="cpu")
    backend = cls()
    backend.initialize(kernel_config_of(system, cls))
    backend.bind_system(system)
    metrics = backend.train_step(torch.randn(4, 8), torch.randint(0, 4, (4,)))
    print("bound train_step:", sorted(metrics))


if __name__ == "__main__":
    main()
