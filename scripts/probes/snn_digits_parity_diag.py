"""SNN/digits kernel step-parity diagnostic (TODO137 Phase 8).

The SNN kernel backend simulates its own Poisson/LIF stack (100 steps,
refractory, surrogate STDP) and exposes no ``forward``; the composed
system settles layerwise LIF membranes (deterministic) and its
temporal-trace credit differentiates timing-asymmetric STDP over the
spike rasters — the input layer's pre-synaptic rasters are
Bernoulli(sigmoid(x)) draws, the one RNG consumer in the step.
Reproduces the SNN cell (digits, spike_integration +
temporal_trace, euclidean update, CUDA, seed 0) and prints where the
one-step probe diverges: forward parity first, then per-parameter
reference vs kernel deltas, plus the reference spike counts.

Measured 2026-12-13: before, the kernel exposed no ``forward`` and
moved every weight (delta norms 5.26/5.47/0.28) against an identically
zero reference step (zero spike rasters at starting gains). After the
bound-reference alignment (layerwise LIF settle + timing-STDP traces,
first-layer Bernoulli(sigmoid(x)) draws replayed by the gate's RNG
snapshot): forward max_abs_diff 0, step identically zero on both
sides. On a nonzero-spike factory cell the aligned mirror is exact
under matched RNG (cosine 1.0, max_abs 0; lock
``test_snn_reference_parity_lock.py``).

Run: uv run python scripts/probes/snn_digits_parity_diag.py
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
            "dynamics": "spike_integration",
            "plasticity": "null",
            "credit": "temporal_trace",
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
    print("geometry config:", system.geometry.config)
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
        for attr in ("_momentum", "_num_steps", "_threshold", "supports_momentum"):
            if hasattr(backend, attr):
                print(f"  {attr} = {getattr(backend, attr)!r}")
        print("  has forward:", callable(getattr(backend, "forward", None)))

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
    ref_t = reference[0] if isinstance(reference, tuple) else reference
    print("forward ref shape:", tuple(ref_t.shape))
    try:
        kernel_out = backend.forward(probe_x)  # type: ignore[union-attr]
        kernel_logits = kernel_out[0] if isinstance(kernel_out, tuple) else kernel_out
        print("forward kernel shape:", tuple(kernel_logits.shape))
        if ref_t.shape == kernel_logits.shape:
            diff = (ref_t - kernel_logits).abs()
            cos = torch.nn.functional.cosine_similarity(
                ref_t.reshape(-1).unsqueeze(0),
                kernel_logits.reshape(-1).unsqueeze(0),
                dim=1,
            ).item()
            print(f"forward max_abs_diff={diff.max().item():.6g} cosine={cos:.6f}")
    except Exception as exc:  # ruff: ignore[blind-except] - diag reports, never raises
        print(f"forward kernel raised: {type(exc).__name__}: {exc}")

    if probe_y is None:
        return

    # Reference settled state: spike counts + raster sums per layer.
    from computronium.ontology.system import SystemState

    state = SystemState(x=probe_x, y=probe_y)
    settled = system.dynamics.settle(
        state, system.geometry, system.substrate, target=None
    )
    acts = settled.activations
    print(
        "settled acts:",
        [tuple(a.shape) for a in acts] if isinstance(acts, list) else type(acts),
    )
    rasters = getattr(settled, "spike_rasters", None)
    if rasters:
        for li, layer_rasters in enumerate(rasters):
            steps = len(layer_rasters) if isinstance(layer_rasters, list) else "?"
            total = (
                sum(r.sum().item() for r in layer_rasters)
                if isinstance(layer_rasters, list)
                else float("nan")
            )
            print(f"rasters layer {li}: steps={steps} total_spikes={total}")
    print("forward ref[0,:4]:", ref_t[0, :4].tolist())

    # Step parity, per parameter.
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
    system.update._momentum_buffers.clear()  # ruff: ignore[private-member-access]
    system.attach_kernel_backend(backend)
    try:
        backend.train_step(probe_x, probe_y)  # type: ignore[union-attr]
    except Exception as exc:  # ruff: ignore[blind-except] - diag reports, never raises
        print(f"kernel train_step raised: {type(exc).__name__}: {exc}")
        return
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
