# Kernel Backend Development Guide

Status: 2026-12-13 (TODO137 P17: rewritten to the bound-only protocol.
Phases 11–16 deleted the dual-use surfaces — standalone training modes,
trainer kernel branch, lazy registration shim, unwired launchers —
that the previous text described.)

This guide documents how to add or extend a `KernelBackend` for a
bio-plausible algorithm family, and how the infra consumes it at runtime.

## 1. The protocol surface

All kernels live under `computronium/acceleration/`. One module per family
(`fa_kernels.py`, `hebbian_kernels.py`, `ff_kernels.py`, `tp_kernels.py`,
`pc_kernels.py`, `snn_kernels.py`, `eqprop_kernel_backend.py`,
`mep_kernels.py`, `backprop_kernels.py`), plus the bound-rung backends
(`bound_backends.py`: FastWeight, PC-ALM, TileMesh). The protocol itself
is `acceleration/kernel_backend.py::KernelBackend`:

```python
class KernelBackend(Protocol):
    name: AlgorithmFamily
    supported_dtypes: tuple[torch.dtype, ...]
    supports_autograd: bool
    requires_settle: bool
    memory_complexity: str        # "O(1)", "O(L)", "O(L*H)" — declared, not measured
    complexity_verified: bool = False
    available: bool = True
    unavailable_reason: str | None = None
    supports_momentum: bool = False   # declared euclidean heavy-ball support (TODO137)
    locality_level: LocalityLevel

    def initialize(self, config: KernelConfig) -> None: ...
    def bind_system(self, system) -> None: ...
    def train_step(self, x, y) -> dict[str, float]: ...
    def forward(self, *args, **kwargs): ...
    def backward(self, *args, **kwargs): ...
    def update_weights(self, *args, **kwargs) -> None: ...
    def get_memory_stats(self) -> dict[str, float | None]: ...
    def get_settle_telemetry(self) -> dict[str, object] | None: ...
```

`supports_momentum` is declared, never inferred: the attach gate (§2)
threads euclidean momentum only to backends that declare they carry the
heavy-ball buffer in their bound step.

Registration is explicit, not lazy. `acceleration/__init__.py` holds the
one stated call site (`_register_standard_kernels`, TODO36 §4.3): it
registers the ten standard families × all `HardwareTarget`s when the
package is imported (any submodule import runs package init first).
```python
KernelRegistry.register(AlgorithmFamily.FA, HardwareTarget.CUDA, FAKernelBackend)
```
The bound-rung backends are not in that loop: they attach through
dispatch arms (`acceleration/coordinate.py::select_backend_class` keyed
by the composed coordinate), because their step is the bound system's
own composed step, not a standalone kernel.

## 2. The one consumption route: bind, attach, gate

Backends are bound-only (TODO137 P11). There is no standalone mode:
`bind_system(system)` is the only layer/system source, there is no
`set_model_ref`, and an unbound backend's `train_step` raises
`RuntimeError`. There is likewise no trainer kernel branch and no
`kernel_train_step` seam (both deleted P11): the composed system's own
`train_step` consumes the attached backend.

Attachment goes through one function,
`acceleration/dispatch.py::finish_with_backend(system, spec, requested)`:

- The rung is spec-declared (`resolve_rung`); runtime availability is
  never probed by compiling launchers (P11). `"auto"` is conservative:
  an unpromoted rung, a coordinate with no arm, an unaligned mirror, or
  a parity-gate mismatch detaches to the reference rung and logs it.
  An explicit `"kernel"` request that cannot be honoured raises
  `ValueError` naming the coordinate.
- The attach parity gate (`experiment/kernel/evaluate.py`) probes one
  step: kernel forward/step must agree with the reference step (the
  per-family locks in §4 pin the same agreement by manual arithmetic).
  Stochastic steps compare like-for-like: the gate snapshots ambient
  CPU+CUDA RNG before the reference side and replays it for the kernel
  side (P8).
- Momentum: euclidean heavy ball threads only when the backend declares
  `supports_momentum`; a non-euclidean update refuses outright, and an
  incapable backend + momentum detaches (logged) on auto.

Rule of thumb: **derive everything from the bound system, never from
config `extra` hints alone.** `bind_system` stores the composed system;
the bound step reads dims, geometry activation, dynamics settle knobs,
learning rate and clips from the system and the threaded `KernelConfig`
(`kernel_config_of`), because `extra` hints can disagree with the
resolved composition and silently change the trained algorithm.

## 3. Settle/telemetry surface

`get_settle_telemetry()` returns `dict[str, object] | None` — `None`
when the family has no settling dynamics (e.g. FA). Settling backends
store the last loop's telemetry in `self._last_settle_telemetry`
(`steps`, `converged`, …) and return it (EqProp and PC backends are the
pattern). Shared settle primitives live in
`core/local_learning/settling.py` (`settle_state`, `settle_universal`,
`settle_activations_list`, `energy_gradient_descent`; `SettleProtocol`
for algorithm-side drivers). A kernel backend's settle is its bound
dynamics' own driver — never a second settle loop with its own maths.

## 4. Parity gates

Every backend must reproduce the reference step, pinned by manual
arithmetic — not by comparing the kernel against itself:

- Per-family locks: `tests/property/test_{fa,ff,pc,pepita,tp,snn,hebbian,mep,eqprop}_reference_parity_lock.py`
  and `test_backprop_step_parity_lock.py` (multi-step, including the
  2-step heavy-ball trajectory where momentum is declared).
- Gate locks: `test_attach_parity_lock.py` (detach/refuse/momentum
  semantics, RNG replay) and `test_kernel_momentum_lock.py`
  (declarations buffered at the right seams; arm enumeration proving
  which coordinates can reach a kernel rung).
- Reach: `tests/acceleration/test_backend_reach.py` (an armed
  coordinate binds and trains the real system, never a private copy)
  and `test_rung_parity.py` (rung selection + compile census).
- The defect audit (`tests/acceleration/test_defect_class_audit.py`)
  locks the structural classes: no uncalled torch twin, no unwired
  launcher, every `@triton.jit` fixture compiles.

Adding a backend = parity lock + registration/arm wiring (see the
ontology-primitive checklist in `AGENTS.md`). A backend whose step
cannot reproduce the reference step does not attach; that is the gate
working, not a bug to route around.

## 5. MEP Triton ops

There is no MEP `backend="triton"` toggle. `MEP_TritonOps`
(`acceleration/triton_kernels.py`) carries exactly one op family:
Muon Newton–Schulz GEMMs (`muon_orthogonalize(W, ns_steps=5)`), wired
through the core `newton_schulz5` — the single source for all Muon
callers (P12). The Dion, Fisher and EP-settle ops were deleted in P12:
no bound-step counterpart exists for them (the Fisher form did not even
match the reference maths). Parity lives in
`tests/integration/test_kernel_equivalence.py` and
`tests/acceleration/test_rung_parity.py`.

## 6. Debugging / gotchas

- Use `torch.isfinite(x).all()` liberally in probes; the most common backend bug
  class is division by an unnormalized quantity (e.g. Newton-Schulz without an
  up-front norm clamp).
- `except E, F` (comma-separated tuple) is valid Python 3.14+ per PEP 758 and
  parses as `except (E, F)`; it is not the old Python-2 exception binding.
- Do not import `tests/` modules from production code.
