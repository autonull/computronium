"""TP/digits kernel step-parity diagnostic (TODO137 Phase 4).

The TODO137 Phase 3 declaration left TP's cell unreachable twice over:
``predictive_settling + target_inversion`` was void by the declared
legality table (``PREDICTIVE_SETTLING_CREDITS`` excluded the credit the TP
spec composes), and the legacy kernel step diverged from the composed
step. This probe reproduces the TP cell (digits, target_inversion credit,
euclidean update, CUDA, seed 0) and prints where the one-step probe
diverges: forward parity first, then per-parameter reference vs kernel
deltas (cosine, max-abs, norms) for one training batch.

Measured 2026-12-13: before the bound-reference TP alignment, step deltas
diverged (ALL cosine 0.896, kernel norm 12.8x reference — the missing
``feedback_scale`` 0.01 against a 10x-too-small legacy ``lr``, tanh where
the composed geometry is relu, and no ``forward`` for the gate to read).
After: cosine 1.0, max_abs_diff 1.8e-12; the families bench then attaches
TP/digits on the kernel rung at momentum 0.9.

Run: uv run python scripts/probes/tp_digits_parity_diag.py
"""

from __future__ import annotations

import torch

from computronium.acceleration.dispatch import finish_with_backend
from computronium.acceleration.registry import find_algorithm_for_coordinate
from computronium.core.pipeline import run_train_step
from computronium.experiment.kernel import evaluate as ev
from computronium.measure.systems import coordinate_for


def _coordinate():
    return coordinate_for(
        {
            "substrate": "digital",
            "geometry": "feedforward",
            "dynamics": "predictive_settling",
            "plasticity": "null",
            "credit": "target_inversion",
            "update": "euclidean",
        },
        "digits",
        device="cuda",
    )


def main() -> None:
    coordinate = _coordinate()
    task = ev._task("digits", "cuda")  # ruff: ignore[private-member-access]
    shape = ev.task_shape("digits", "cuda")
    ev._warm_composition(coordinate, None, shape, 0, task)  # ruff: ignore[private-member-access]
    ev._set_seeds(0, True)  # ruff: ignore[private-member-access]
    cell = ev._compose_cell(coordinate, None, shape, 0, task)  # ruff: ignore[private-member-access]
    system = cell.system
    system.to("cuda")

    print("coordinate:", coordinate.cell_key())
    print("dynamics config:", system.dynamics.config)
    print("credit config:", system.credit.config)
    print("update config:", system.update.config)
    print("params:", {k: tuple(v.shape) for k, v in system.geometry.params.items()})

    alg_spec = find_algorithm_for_coordinate(coordinate)
    print(
        "alg_spec:",
        None if alg_spec is None else (alg_spec.id, alg_spec.status, alg_spec.parity),
    )
    if alg_spec is None:
        return
    finish_with_backend(system, alg_spec, "kernel")
    backend = getattr(system, "_kernel_backend", None)
    print("backend:", type(backend).__name__)
    if backend is not None:
        for attr in ("_lr", "_momentum", "_beta", "_feedback_scale", "_grad_clip"):
            if hasattr(backend, attr):
                print(f"  {attr} = {getattr(backend, attr)!r}")
        print("  reference_aligned:", getattr(backend, "_reference_aligned", None))
        cfg = getattr(backend, "_config", None)
        print("  config.extra:", None if cfg is None else cfg.extra)

    probe = ev._parity_probe(system, task, "cuda")  # ruff: ignore[private-member-access]
    if probe is None:
        print("probe: None")
        return
    probe_x, probe_y = probe
    print(
        "probe x/y:",
        tuple(probe_x.shape),
        None if probe_y is None else tuple(probe_y.shape),
        probe_y.dtype if probe_y is not None else None,
    )

    reference = system.forward(probe_x)
    kernel_logits, _ = backend.forward(probe_x)
    ref_t = reference[0] if isinstance(reference, tuple) else reference
    print(
        "forward ref shape:",
        tuple(ref_t.shape),
        "kernel shape:",
        tuple(kernel_logits.shape),
    )
    if ref_t.shape == kernel_logits.shape:
        diff = (ref_t - kernel_logits).abs()
        cos = torch.nn.functional.cosine_similarity(
            ref_t.reshape(-1).unsqueeze(0),
            kernel_logits.reshape(-1).unsqueeze(0),
            dim=1,
        ).item()
        print(f"forward max_abs_diff={diff.max().item():.6g} cosine={cos:.6f}")
        print("forward ref[0,:4]:", ref_t[0, :4].tolist())
        print("forward ker[0,:4]:", kernel_logits[0, :4].tolist())

    if probe_y is None:
        return

    initial = {n: p.detach().clone() for n, p in system.geometry.params.items()}
    system.detach_kernel_backend()
    run_train_step(
        system.substrate,
        system.geometry,
        system.dynamics,
        system.credit,
        system.update,
        probe_x,
        probe_y,
        loss_fn=getattr(system, "loss_fn", None),
    )
    ref_delta = {
        n: (p.detach() - initial[n]) for n, p in system.geometry.params.items()
    }
    with torch.no_grad():
        for n, v in initial.items():
            system.geometry.params[n].copy_(v)
    system.attach_kernel_backend(backend)
    backend.train_step(probe_x, probe_y)
    ker_delta = {
        n: (p.detach() - initial[n]) for n, p in system.geometry.params.items()
    }

    for n in initial:
        r, k = ref_delta[n].reshape(-1), ker_delta[n].reshape(-1)
        cos = (
            torch.nn.functional.cosine_similarity(
                r.unsqueeze(0), k.unsqueeze(0), dim=1
            ).item()
            if r.norm() > 0 and k.norm() > 0
            else float("nan")
        )
        print(
            f"param {n}: ref_norm={r.norm().item():.6g} ker_norm={k.norm().item():.6g} "
            f"cosine={cos:.6f} max_abs_diff={(r - k).abs().max().item():.6g}"
        )
    r_all = torch.cat([d.reshape(-1) for d in ref_delta.values()])
    k_all = torch.cat([d.reshape(-1) for d in ker_delta.values()])
    cos = torch.nn.functional.cosine_similarity(
        r_all.unsqueeze(0), k_all.unsqueeze(0), dim=1
    ).item()
    print(
        f"ALL: cosine={cos:.6f} max_abs_diff={(r_all - k_all).abs().max().item():.6g} (gate: cos>=0.95, max<=1e-3)"
    )


if __name__ == "__main__":
    main()
