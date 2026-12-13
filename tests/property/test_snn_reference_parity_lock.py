"""Lock: the bound SNN kernel reproduces the reference timing-STDP step.

TODO137 Phase 8 step parity (snn/digits cell): the composed system's
``SpikeIntegrationDynamics`` integrates each layer's constant current
into LIF membranes (spike-and-reset, per-step rasters) and its
``TemporalTraceCredit`` differentiates timing-asymmetric STDP over
those rasters — eligibility traces, first-layer pre-synaptic spikes
Bernoulli rate-encoded from ``sigmoid(x)`` — weights only, the credit
declares no bias gradients. A bound ``SNNKernelBackend`` adopts those
semantics at ``bind_system`` (its legacy path simulates a private
100-step Poisson stack and exposes no forward) and must land on the
same parameters step for step, momentum included.

The first layer's Bernoulli draws are the step's only RNG consumption;
expected values seed the stream identically before each side's draws
(the attach gate replays the snapshot the same way, Phase 8 gate fix).
Expected values are manual settle + trace arithmetic, not kernel calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig
from computronium.acceleration.snn_kernels import SNNKernelBackend

MOMENTUM = 0.9
LR = 0.1
A_PLUS = 1.0
A_MINUS = 0.5
TAU_PRE = 0.9
TAU_POST = 0.9
CREDIT_CLIP = 0.05
UPDATE_CLIP = 0.5
SETTLE_STEPS = 5
SETTLE_SR = 0.5
THRESHOLD = 0.5
DRAW_SEED = 7


def _cell():
    torch.manual_seed(13)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 1.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 1.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    geometry = SimpleNamespace(
        params=params,
        config=SimpleNamespace(topology_type="feedforward", recurrent_weight=None),
        _layers=[
            torch.nn.Linear(3, 2, bias=False),
            torch.nn.ReLU(),
            torch.nn.Linear(2, 2, bias=False),
        ],
    )
    system = SimpleNamespace(
        geometry=geometry,
        credit=SimpleNamespace(
            config=SimpleNamespace(
                credit_type="temporal_trace",
                a_plus=A_PLUS,
                a_minus=A_MINUS,
                tau_pre=TAU_PRE,
                tau_post=TAU_POST,
                grad_clip=CREDIT_CLIP,
                homeostatic_scaling=False,
            )
        ),
        dynamics=SimpleNamespace(
            config=SimpleNamespace(
                dynamics_type="spike_integration",
                max_steps=SETTLE_STEPS,
                step_size=SETTLE_SR,
                threshold=THRESHOLD,
            )
        ),
    )
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, system, x, y


def _settle(weights, biases, x):
    acts = [x]
    rasters = []
    h = x
    for w, b in zip(weights, biases, strict=True):
        current = torch.nn.functional.linear(h, w, b)
        v = torch.zeros_like(current)
        layer_rasters = []
        for _ in range(SETTLE_STEPS):
            v += SETTLE_SR * (-v + current)
            spikes = v > THRESHOLD
            layer_rasters.append(spikes.float())
            v = torch.where(spikes, torch.zeros_like(v), v)
        rasters.append(layer_rasters)
        acts.append(v)
        h = v
    return acts, rasters


def _expected_step(params, buffers, x, y):
    weights = [
        params["0.weight"].detach().clone(),
        params["2.weight"].detach().clone(),
    ]
    biases = [
        params["0.bias"].detach().clone(),
        params["2.bias"].detach().clone(),
    ]
    acts, rasters = _settle(weights, biases, x)
    batch = x.shape[0]
    grads = []
    for idx in range(2):
        post = rasters[idx]
        if idx == 0:
            probs = torch.sigmoid(acts[0])
            pre = [(torch.rand_like(probs) < probs).float() for _ in range(len(post))]
        else:
            pre = rasters[idx - 1]
        pre_trace = torch.zeros_like(pre[0])
        for spikes in pre:
            pre_trace = TAU_PRE * pre_trace + spikes
        post_trace = torch.zeros_like(post[0])
        for spikes in post:
            post_trace = TAU_POST * post_trace + spikes
        pot = A_PLUS * (post[-1].T @ pre_trace) / batch
        dep = A_MINUS * (post_trace.T @ pre[-1]) / batch
        grad = -(pot - dep)
        if (norm := grad.norm()) > CREDIT_CLIP:
            grad *= CREDIT_CLIP / (norm + 1e-8)
        grads.append(grad)
    total = torch.linalg.vector_norm(torch.stack([g.norm() for g in grads]))
    if total > UPDATE_CLIP:
        scale = UPDATE_CLIP / (total + 1e-8)
        grads = [g * scale for g in grads]
    updated = dict(params)
    new_buffers = {}
    for idx, name in enumerate(("0.weight", "2.weight")):
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grads[idx])) + grads[idx]
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_snn_kernel_reproduces_reference_timing_step() -> None:
    assert SNNKernelBackend.supports_momentum is True
    params, system, x, y = _cell()
    backend = SNNKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=SNNKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={
                "momentum": MOMENTUM,
                "learning_rate": LR,
                "grad_clip": UPDATE_CLIP,
            },
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    biases0 = {n: p.detach().clone() for n, p in params.items() if "bias" in n}
    buffers = {}
    expected = params
    for _ in range(2):
        torch.manual_seed(DRAW_SEED)
        expected, buffers = _expected_step(expected, buffers, x, y)
        torch.manual_seed(DRAW_SEED)
        backend.train_step(x, y)
        for name in ("0.weight", "2.weight"):
            torch.testing.assert_close(params[name].detach(), expected[name])
    for name, before in biases0.items():
        torch.testing.assert_close(params[name].detach(), before)


def test_lif_step_triton_matches_constant_current_loop() -> None:
    """TODO137 P12: the wired LIF wrapper (constant-current kernel mode)
    reproduces the bound settle loop step for step on CPU and CUDA."""
    import pytest

    from computronium.acceleration.snn_kernels import lif_step_triton

    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    for device in devices:
        torch.manual_seed(9)
        current = torch.randn(4, 6, device=device)
        v_expected = torch.zeros(4, 6, device=device)
        v_actual = torch.zeros(4, 6, device=device)
        for _ in range(5):
            v_expected += 0.5 * (-v_expected + current)
            spikes_expected = v_expected > 0.5
            v_expected = torch.where(
                spikes_expected, torch.zeros_like(v_expected), v_expected
            )
            v_actual, spikes = lif_step_triton(v_actual, current, 0.5, 0.5)
            torch.testing.assert_close(spikes, spikes_expected.float())
            torch.testing.assert_close(v_actual, v_expected, atol=1e-6, rtol=1e-5)
    if not torch.cuda.is_available():
        pytest.skip("cuda leg not run")
