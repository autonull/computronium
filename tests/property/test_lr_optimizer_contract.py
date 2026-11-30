"""LearningRuleOptimizer contract lock (TODO110 Phase 3).

Proves the invariant that LearningRuleOptimizer.step(x, target) owns the
forward/backward pass internally and is incompatible with the PyTorch
`loss.backward(); optimizer.step()` idiom.
"""

from __future__ import annotations

import pytest
import torch
from torch import nn
from torch.optim import Optimizer

from computronium.core.local_learning.rules.base import (
    BioOptimizer,
    LearningRuleOptimizer,
    TransitionGraph,
    is_learning_rule_optimizer,
)


class DummyTransitionModel(nn.Module, TransitionGraph):
    """Minimal TransitionGraph for testing."""

    def __init__(self) -> None:
        super().__init__()
        self.layers = nn.ModuleList([nn.Linear(4, 8), nn.Linear(8, 2)])

    def transition_modules(self) -> list[nn.Module]:
        return list(self.layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        for layer in self.layers:
            x = layer(x)
        return x


class ConcreteLROptimizer(LearningRuleOptimizer):
    """Concrete implementation for testing the contract."""

    def step(self, x: torch.Tensor, target: torch.Tensor | None = None) -> None:
        # Simulate a local learning rule update
        # This owns the forward/backward - no closure, no loss.backward()
        self.model.zero_grad()
        _output = self.model(x)
        # Direct parameter update without autograd backward
        with torch.no_grad():
            for p, buf in zip(self.params, self.buffers, strict=True):
                # Dummy update: move params toward zero
                buf.mul_(self.defaults.get("momentum", 0.9)).add_(p * 0.01)
                if self.defaults.get("weight_decay", 0.0) > 0:
                    p.mul_(
                        1
                        - self.defaults["weight_decay"] * self.defaults.get("lr", 0.01)
                    )
                p.add_(buf, alpha=-self.defaults.get("lr", 0.01))


class TestLearningRuleOptimizerContract:
    """Tests for the LearningRuleOptimizer step contract."""

    def test_step_signature_is_x_target_not_closure(self) -> None:
        """step(x, target) not step(closure)."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        # Must accept (x, target)
        x = torch.randn(2, 4)
        target = torch.randn(2, 2)
        opt.step(x, target)  # Should not raise

    def test_step_cannot_accept_closure(self) -> None:
        """Passing a closure raises TypeError (signature mismatch)."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        def closure() -> torch.Tensor:
            return torch.tensor(1.0)

        # LearningRuleOptimizer.step doesn't accept closure kwarg
        try:
            opt.step(closure)  # type: ignore[arg-type]
            # If it doesn't raise, the signature is wrong
            raise AssertionError("step should not accept closure as first arg")
        except TypeError:
            pass  # Expected

    def test_step_owns_forward_pass(self) -> None:
        """step internally calls model(x) - user doesn't call model.forward."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        # User provides only x and target; no forward call needed
        x = torch.randn(2, 4)
        target = torch.randn(2, 2)

        # This should work without user calling model(x) first
        opt.step(x, target)

    def test_step_owns_backward_pass(self) -> None:
        """step handles gradient computation internally - no loss.backward()."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        x = torch.randn(2, 4)
        target = torch.randn(2, 2)

        # No loss computation, no backward() call by user
        opt.step(x, target)

        # Parameters should have been updated
        # (concrete implementation does a dummy update)
        for p in model.parameters():
            assert p.grad is None or p.grad.eq(0).all(), (
                "LearningRuleOptimizer should not leave gradients from autograd backward"
            )

    def test_incompatible_with_pytorch_optimizer_idiom(self) -> None:
        """Cannot be used as `loss.backward(); opt.step()`."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        x = torch.randn(2, 4)
        target = torch.randn(2, 2)

        # This is the WRONG way to use LearningRuleOptimizer
        output = model(x)
        loss = (output - target).pow(2).sum()
        loss.backward()

        # Calling step now would be incorrect - it expects (x, target), not ()
        try:
            opt.step()  # type: ignore[call-arg]
            raise AssertionError("step() without args should fail")
        except TypeError:
            pass  # Expected - signature mismatch

    def test_zero_grad_clears_gradients(self) -> None:
        """zero_grad clears parameter gradients."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        x = torch.randn(2, 4)
        target = torch.randn(2, 2)
        loss = (model(x) - target).pow(2).sum()
        loss.backward()

        for p in model.parameters():
            assert p.grad is not None

        opt.zero_grad()

        for p in model.parameters():
            assert p.grad is None or p.grad.eq(0).all()

    def test_is_learning_rule_optimizer_narrows(self) -> None:
        """is_learning_rule_optimizer narrows to LearningRuleOptimizer."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        assert is_learning_rule_optimizer(opt)
        assert not is_learning_rule_optimizer(
            torch.optim.SGD(model.parameters(), lr=0.01)
        )

    def test_inherits_from_biooptimizer(self) -> None:
        """LearningRuleOptimizer is a BioOptimizer."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        assert isinstance(opt, BioOptimizer)
        assert isinstance(opt, Optimizer)

    def test_buffers_created_on_init(self) -> None:
        """Momentum buffers created at initialization."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model)

        assert len(opt.buffers) == len(list(model.parameters()))
        for buf, param in zip(opt.buffers, model.parameters(), strict=True):
            assert buf.shape == param.shape
            assert buf.device == param.device or buf.device.type == "cpu"

    def test_device_sync_on_step(self) -> None:
        """Buffers are moved to parameter device on step."""
        if not torch.cuda.is_available():
            pytest.skip("CUDA not available")

        model = DummyTransitionModel().cuda()
        opt = ConcreteLROptimizer(model.parameters(), model)
        opt.step(torch.randn(2, 4, device="cuda"), torch.randn(2, 2, device="cuda"))
        for buf, param in zip(opt.buffers, model.parameters(), strict=True):
            assert buf.device == param.device

    def test_step_updates_parameters(self) -> None:
        """step actually modifies model parameters."""
        model = DummyTransitionModel()
        opt = ConcreteLROptimizer(model.parameters(), model, lr=0.1)

        x = torch.randn(2, 4)
        target = torch.randn(2, 2)

        # Store initial params
        initial_params = [p.clone() for p in model.parameters()]

        opt.step(x, target)

        # Params should have changed
        for p_init, p_now in zip(initial_params, model.parameters(), strict=True):
            assert not torch.equal(p_init, p_now)


class TestBioOptimizerContract:
    """Tests for the base BioOptimizer contract."""

    def test_biooptimizer_step_requires_closure(self) -> None:
        """BioOptimizer.step follows PyTorch Optimizer contract (closure)."""

        class ConcreteBioOpt(BioOptimizer):
            def step(self, closure=None, **kwargs):
                if closure is None:
                    raise ValueError("BioOptimizer requires closure")
                return closure()

        model = DummyTransitionModel()
        opt = ConcreteBioOpt(model.parameters(), model)

        # Must provide closure
        loss_val = opt.step(closure=lambda: torch.tensor(1.0))
        assert loss_val.item() == 1.0

    def test_biooptimizer_zero_grad(self) -> None:
        """BioOptimizer.zero_grad works."""
        model = DummyTransitionModel()

        class ConcreteBioOpt(BioOptimizer):
            def step(self, closure=None, **kwargs):
                pass

        opt = ConcreteBioOpt(model.parameters(), model)

        x = torch.randn(2, 4)
        target = torch.randn(2, 2)
        loss = (model(x) - target).pow(2).sum()
        loss.backward()

        opt.zero_grad()

        for p in model.parameters():
            assert p.grad is None or p.grad.eq(0).all()


class TestLearningRuleOptimizerSubclasses:
    """Contract tests that apply to any LearningRuleOptimizer subclass."""

    def make_optimizer(self, model: TransitionGraph) -> LearningRuleOptimizer:
        """Override to test custom implementations."""
        return ConcreteLROptimizer(model.parameters(), model)

    def test_step_accepts_x_and_optional_target(self) -> None:
        model = DummyTransitionModel()
        opt = self.make_optimizer(model)

        x = torch.randn(2, 4)
        # target is optional
        opt.step(x)
        opt.step(x, torch.randn(2, 2))

    def test_step_does_not_require_autograd(self) -> None:
        """step can work without autograd (e.g., local rules)."""
        model = DummyTransitionModel()
        opt = self.make_optimizer(model)

        x = torch.randn(2, 4)
        with torch.no_grad():
            opt.step(x, torch.randn(2, 2))

        # Should complete without error

    def test_model_attribute_accessible(self) -> None:
        model = DummyTransitionModel()
        opt = self.make_optimizer(model)

        assert opt.model is model

    def test_params_attribute_is_parameter_list(self) -> None:
        model = DummyTransitionModel()
        opt = self.make_optimizer(model)

        assert isinstance(opt.params, list)
        for p in opt.params:
            assert isinstance(p, nn.Parameter)
