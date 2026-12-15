"""Bound-rung backends: the algorithm's step run on the system it is attached to.

Three coordinates have a declared kernel rung whose acceleration lives in the
axis primitives, not in a second training loop: PC-ALM's settle is the compiled
``pcalm_kernels`` loop inside :class:`PCALMDynamics`, the tile mesh runs through
:class:`TileGeometry`, and fast weights step through
:class:`FastWeightPlasticity`.  What was missing was the *arm*: a backend class
that binds the composed system and runs one step through it.  Without one the
coordinate had no dispatch target and the kernel rung was unreachable.

These classes hold no network of their own.  ``bind_system`` stores the system
and ``train_step`` runs the same axes the reference rung runs, which is the
contract ``tests/acceleration/test_backend_reach.py`` enforces: an arm that
trains a private copy reports metrics the system never reads.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from torch import Tensor

from computronium.acceleration.kernel_backend import AlgorithmFamily

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Protocol

    from computronium.acceleration.kernel_backend import KernelConfig
    from computronium.ontology import (
        CreditAssignment,
        Geometry,
        ParameterUpdate,
        StateDynamics,
        Substrate,
    )

    class _Plasticity(Protocol):
        def initial_psi(
            self, context: object, batch_size: int
        ) -> dict[str, Tensor]: ...

    class _JointAxes(Protocol):
        """The six axes and the context a plastic composition exposes."""

        substrate: Substrate
        geometry: Geometry
        dynamics: StateDynamics
        plasticity: _Plasticity
        credit: CreditAssignment
        update: ParameterUpdate
        loss_fn: Callable[[Tensor, Tensor], Tensor] | None

        @property
        def context(self) -> object: ...

        def forward(self, x: Tensor) -> Tensor: ...


__all__ = [
    "FastWeightKernelBackend",
    "PCALMKernelBackend",
    "TileMeshKernelBackend",
]


class _BoundSystemBackend:
    """A backend that runs the bound system's own composed training step.

    Subclasses declare the algorithm family and whether the composition is
    the 6-D (plastic) pipeline. The step itself is not duplicated: the axes
    carry the maths.
    """

    name: AlgorithmFamily
    # The bound step runs the composed system's own update rule — momentum
    # buffers included — so heavy ball is carried by construction (TODO137).
    supports_momentum = True
    _plastic = False

    def __init__(self) -> None:
        self._system: _JointAxes | None = None

    def initialize(self, config: KernelConfig) -> None:
        """No-op: bound backends read every knob from the bound system."""

    def bind_system(self, system: _JointAxes) -> None:
        self._system = system

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """The bound system's own forward (the attach gate's probe surface)."""
        if self._system is None:
            raise RuntimeError(
                f"{type(self).__name__} is not bound to a system; "
                "call bind_system(system) first"
            )
        return self._system.forward(x), []

    def train_step(
        self, x: Tensor, y: Tensor, **graph_kwargs: object
    ) -> dict[str, float]:
        from computronium.core.pipeline import run_train_step

        system = self._system
        if system is None:
            raise RuntimeError(
                f"{type(self).__name__} is not bound to a system; "
                "call bind_system(system) first"
            )
        axes = (
            system.substrate,
            system.geometry,
            system.dynamics,
            system.credit,
            system.update,
        )
        graph_inputs: dict[str, Tensor] = {}
        for key in ("edge_index", "batch"):
            value = graph_kwargs.get(key)
            if isinstance(value, Tensor):
                graph_inputs[key] = value
        if not self._plastic:
            return run_train_step(
                *axes,
                x,
                y,
                loss_fn=system.loss_fn,
                **graph_inputs,  # pyright: ignore[reportArgumentType] - graph_inputs holds only edge_index/batch
            )
        psi = system.plasticity.initial_psi(system.context, batch_size=x.shape[0])
        return run_train_step(
            *axes,
            x,
            y,
            plasticity=system.plasticity,
            psi=psi,
            context=system.context,
            loss_fn=system.loss_fn,
            **graph_inputs,
        )


class FastWeightKernelBackend(_BoundSystemBackend):
    """Fast weights: the outer-product memory steps through the P axis."""

    name = AlgorithmFamily.HEBBIAN
    _plastic = True


class PCALMKernelBackend(_BoundSystemBackend):
    """PC-ALM: the primal-dual settle runs as the compiled PC-ALM loop."""

    name = AlgorithmFamily.PCALM


class TileMeshKernelBackend(_BoundSystemBackend):
    """TileNet: one step over the tile-mesh geometry's own weighted graph."""

    name = AlgorithmFamily.TILE
