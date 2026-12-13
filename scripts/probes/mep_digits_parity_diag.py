"""MEP/digits kernel step-parity diagnostic (TODO137 Phase 6).

The TODO137 Phase 2 declaration buffered the legacy EP seam, but the
legacy step produced NaN on the composed routing cell: ``KernelConfig``
carried ``beta=0.0`` (``kernel_config_of`` threaded beta only into
``extra``), so the contrastive delta divided by zero. This probe
reproduces the MEP cell (digits, routing plasticity + gradient credit,
euclidean update, CUDA, seed 0) and prints where the one-step probe
diverges: forward parity first, then per-parameter reference vs kernel
deltas (cosine, max-abs, norms) for one training batch.

Measured 2026-12-13: before, every kernel delta was NaN. With beta
threaded (``kernel_config_of`` now sets the ``KernelConfig.beta`` field
from the credit config — the single source), the legacy EP step is
finite but diverges (ALL cosine 0.125; hidden layers move nothing).
After the bound-reference alignment (exact task-loss autograd at the
dynamics-nudged output, weights clipped, biases per ``train_biases``):
forward exact, step bitwise exact (cosine 1.0, max_abs_diff 0). The
families bench then attaches mep/digits on the kernel rung.

Run: uv run python scripts/probes/mep_digits_parity_diag.py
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
            "dynamics": "instantaneous",
            "plasticity": "routing",
            "credit": "gradient",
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
    print("credit config:", system.credit.config)
    print("update config:", system.update.config)
    print("dynamics config:", system.dynamics.config)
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
        for attr in ("_lr", "_momentum", "_beta", "_nudge_beta", "_grad_clip"):
            if hasattr(backend, attr):
                print(f"  {attr} = {getattr(backend, attr)!r}")
        print("  reference_aligned:", getattr(backend, "_reference_aligned", None))
        cfg = getattr(backend, "_config", None)
        print("  config.beta:", None if cfg is None else cfg.beta)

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

    # Forward parity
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

    # Step parity, per parameter. The reference step engages the routing
    # P-axis exactly as the attach gate does (joint systems train through
    # plasticity; a plasticity-free reference is a step the composed
    # system never takes).
    initial = {n: p.detach().clone() for n, p in system.geometry.params.items()}
    system.detach_kernel_backend()
    plasticity_kwargs: dict[str, object] = {}
    plasticity = getattr(system, "plasticity", None)
    context = getattr(system, "context", None)
    if callable(getattr(plasticity, "initial_psi", None)) and context is not None:
        plasticity_kwargs = {
            "plasticity": plasticity,
            "psi": plasticity.initial_psi(context, batch_size=probe_x.shape[0]),
            "context": context,
        }
    run_train_step(
        system.substrate,
        system.geometry,
        system.dynamics,
        system.credit,
        system.update,
        probe_x,
        probe_y,
        loss_fn=getattr(system, "loss_fn", None),
        **plasticity_kwargs,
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
