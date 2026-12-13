"""``dispatch_train_step`` carries no bespoke kernel step (TODO137 P11).

The FF/PEPITA/TP ``kernel_train_step`` and EqProp ``contrastive_step``
bespoke surfaces were deleted with the backends' unbound modes; composed
systems consume their attached backend inside their own ``train_step``.
This dispatcher therefore ignores a ``_kernel_backend`` attribute entirely:
a model exposing only bespoke step methods falls through to BPTT.
"""

from typing import Any, ClassVar

import torch
from torch import nn

from computronium.core.trainer import dispatch_train_step


class _BespokeBackend:
    """A backend exposing only the deleted bespoke contracts."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []

    def kernel_train_step(
        self,
        model: nn.Module,
        config: Any,
        x: torch.Tensor,
        y: torch.Tensor,
        optimizer: object | None = None,
    ) -> dict[str, object]:
        self.calls.append((x, y, optimizer))
        return {"loss": 0.5, "route": "bespoke"}

    def contrastive_step(
        self, x: torch.Tensor, target: torch.Tensor
    ) -> dict[str, float]:
        self.calls.append((x, target))
        return {"loss": 0.25, "route": 1.0}


class _KernelModel(nn.Module):
    def __init__(self, backend: object) -> None:
        super().__init__()
        self.lin = nn.Linear(4, 3)
        self._kernel_backend = backend

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.lin(x)


def _config() -> Any:
    from computronium.core.trainer import _TrainerConfigProtocol

    class _Config(_TrainerConfigProtocol):
        optimizer_kwargs: ClassVar[dict[str, object]] = {}
        extra: ClassVar[dict[str, object]] = {}
        grad_clip: ClassVar[float | None] = None

    return _Config()


def test_bespoke_kernel_surface_is_ignored() -> None:
    backend = _BespokeBackend()
    recorded: list[str] = []
    model = _KernelModel(backend)
    x = torch.randn(2, 4)
    y = torch.randint(0, 3, (2,))
    metrics = dispatch_train_step(
        model,
        x,
        y,
        adapt_input=lambda t: t,
        propagator=None,
        optimizer=torch.optim.SGD(model.parameters(), lr=0.01),
        config=_config(),
        record_path=recorded.append,
    )
    assert backend.calls == []
    assert recorded == ["bptt"]
    assert "logits" in metrics
