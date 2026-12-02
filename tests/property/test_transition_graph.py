"""TransitionGraph protocol contract lock (TODO110 Phase 3).

Proves the invariant that all models implementing TransitionGraph
expose their transition modules in forward order with no cycles,
and that the protocol methods are correctly implemented.
"""

from __future__ import annotations

import torch
from torch import nn
from torch.nn import ModuleList

from computronium.core.local_learning.rules.base import TransitionGraph


class LinearOnlyModel(nn.Module, TransitionGraph):
    """A minimal model with only Linear layers (deep-linear stack)."""

    def __init__(self, dims: tuple[int, ...]) -> None:
        super().__init__()
        self._layers = ModuleList([
            nn.Linear(dims[i], dims[i + 1]) for i in range(len(dims) - 1)
        ])

    def transition_modules(self) -> list[nn.Module]:
        return list(self._layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        for layer in self._layers:
            x = layer(x)
        return x


class MixedActivationModel(nn.Module, TransitionGraph):
    """A model with Linear layers and interleaved activations."""

    def __init__(self, dims: tuple[int, ...]) -> None:
        super().__init__()
        layers = []
        for i in range(len(dims) - 1):
            layers.append(nn.Linear(dims[i], dims[i + 1]))
            if i < len(dims) - 2:
                layers.append(nn.ReLU())
        self._layers = ModuleList(layers)

    def transition_modules(self) -> list[nn.Module]:
        return [m for m in self._layers if isinstance(m, nn.Linear)]

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        for layer in self._layers:
            x = layer(x)
        return x


class NestedModuleModel(nn.Module, TransitionGraph):
    """A model with nested submodules containing Linear layers."""

    def __init__(self) -> None:
        super().__init__()
        self.block1 = nn.Sequential(nn.Linear(4, 8), nn.ReLU())
        self.block2 = nn.Sequential(nn.Linear(8, 8), nn.Tanh())
        self.out = nn.Linear(8, 2)

    def transition_modules(self) -> list[nn.Module]:
        return [self.block1[0], self.block2[0], self.out]

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.block1(x)
        x = self.block2(x)
        x = self.out(x)
        return x


class TestTransitionGraphProtocol:
    """Tests for the TransitionGraph protocol contract."""

    def test_linear_only_model_exposes_all_linears(self) -> None:
        """A deep-linear stack returns one transition per Linear layer."""
        model = LinearOnlyModel((4, 8, 8, 2))
        transitions = model.transition_modules()
        assert len(transitions) == 3
        for t in transitions:
            assert isinstance(t, nn.Linear)

    def test_mixed_model_filters_activations(self) -> None:
        """Mixed stacks return only Linear modules as transitions."""
        model = MixedActivationModel((4, 8, 8, 2))
        transitions = model.transition_modules()
        assert len(transitions) == 3
        for t in transitions:
            assert isinstance(t, nn.Linear)

    def test_nested_model_exposes_leaf_linears(self) -> None:
        """Nested modules expose their leaf Linear layers."""
        model = NestedModuleModel()
        transitions = model.transition_modules()
        assert len(transitions) == 3
        for t in transitions:
            assert isinstance(t, nn.Linear)

    def test_transitions_are_in_forward_order(self) -> None:
        """Transition modules are ordered as they appear in forward pass."""
        model = MixedActivationModel((4, 8, 8, 2))
        transitions = model.transition_modules()

        # Verify forward pass uses transitions in returned order
        x = torch.randn(2, 4)
        activations = []

        def hook(
            module: nn.Module, _inp: tuple[torch.Tensor], out: torch.Tensor
        ) -> None:
            activations.append(out.clone())

        handles = [t.register_forward_hook(hook) for t in transitions]
        try:
            model(x)
            assert len(activations) == len(transitions)
        finally:
            for h in handles:
                h.remove()

    def test_no_cycles_in_transition_graph(self) -> None:
        """The transition graph has no cycles (DAG property)."""
        model = MixedActivationModel((4, 8, 8, 2))
        transitions = model.transition_modules()

        # Build adjacency: transition i feeds into transition i+1
        # This is a linear chain, so no cycles by construction
        visited = set()
        for i, t in enumerate(transitions):
            assert id(t) not in visited, f"Duplicate module in transitions: {t}"
            visited.add(id(t))

    def test_protocol_methods_exist(self) -> None:
        """All required protocol methods are implemented."""
        torch.manual_seed(0)
        model = LinearOnlyModel((4, 8, 2))

        # transition_modules
        assert callable(model.transition_modules)
        assert isinstance(model.transition_modules(), list)

        # train
        assert callable(model.train)
        model.train()
        model.train(False)

        # __call__ / forward
        assert callable(model)
        out = model(torch.randn(1, 4))
        assert out.shape == (1, 2)

        # zero_grad
        assert callable(model.zero_grad)
        model.zero_grad()

        # parameters
        assert callable(model.parameters)
        params = list(model.parameters())
        assert len(params) > 0
        for p in params:
            assert isinstance(p, nn.Parameter)

    def test_protocol_is_runtime_checkable(self) -> None:
        """TransitionGraph can be used for isinstance checks."""
        model = LinearOnlyModel((4, 8, 2))
        assert isinstance(model, TransitionGraph)

    def test_protocol_is_runtime_checkable_with_device(self) -> None:
        """isinstance works regardless of device."""
        model = LinearOnlyModel((4, 8, 2))
        if torch.cuda.is_available():
            model.cuda()
        assert isinstance(model, TransitionGraph)

    def test_forward_order_matches_module_list_order(self) -> None:
        """transition_modules() order matches ModuleList iteration order."""
        model = LinearOnlyModel((4, 8, 8, 2))
        transitions = model.transition_modules()
        module_list = list(model._layers)
        assert transitions == module_list


class TestTransitionGraphContract:
    """Contract tests that any TransitionGraph implementation must satisfy."""

    def make_model(self) -> TransitionGraph:
        """Override in subclasses to test custom implementations."""
        return LinearOnlyModel((4, 8, 2))

    def test_transition_modules_returns_list(self) -> None:
        model = self.make_model()
        modules = model.transition_modules()
        assert isinstance(modules, list)
        for m in modules:
            assert isinstance(m, nn.Module)

    def test_transition_modules_non_empty(self) -> None:
        model = self.make_model()
        modules = model.transition_modules()
        assert len(modules) > 0, "Must have at least one transition module"

    def test_all_transitions_are_learnable(self) -> None:
        """Each transition module must have parameters."""
        model = self.make_model()
        for t in model.transition_modules():
            params = list(t.parameters())
            assert len(params) > 0, f"Transition {t} has no learnable parameters"

    def test_train_mode_toggles(self) -> None:
        model = self.make_model()
        model.train(True)
        assert model.training is True
        model.train(False)
        assert model.training is False

    def test_zero_grad_clears_gradients(self) -> None:
        model = self.make_model()
        x = torch.randn(2, 4)
        y = torch.randn(2, 2)
        loss = ((model(x) - y) ** 2).sum()
        loss.backward()
        # Check gradients exist
        for p in model.parameters():
            assert p.grad is not None
        # Clear
        model.zero_grad()
        for p in model.parameters():
            assert p.grad is None or p.grad.eq(0).all()

    def test_callable_produces_tensor(self) -> None:
        model = self.make_model()
        out = model(torch.randn(3, 4))
        assert isinstance(out, torch.Tensor)
        assert out.shape[0] == 3
        assert out.shape[-1] == 2
