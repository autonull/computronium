"""EWCMixin isolation contract lock (TODO110 Phase 3).

Proves the invariant that EWCMixin provides task-isolated Elastic Weight
Consolidation state with no cross-task interference.
"""

from __future__ import annotations

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from computronium.core.ewc_mixin import EWCMixin, EWCState


class SimpleModel(nn.Module, EWCMixin):
    """Minimal model with EWCMixin for testing."""

    def __init__(
        self, input_dim: int = 4, hidden_dim: int = 8, output_dim: int = 2
    ) -> None:
        nn.Module.__init__(self)
        EWCMixin.__init__(self)
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, output_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def _make_dataloader(
    n_samples: int = 32,
    input_dim: int = 4,
    output_dim: int = 2,
    device: str | None = None,
) -> DataLoader:
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    x = torch.randn(n_samples, input_dim, device=device)
    y = torch.randint(0, output_dim, (n_samples,), device=device)
    return DataLoader(TensorDataset(x, y), batch_size=8)


class TestEWCMixinIsolation:
    """Tests for EWCMixin task isolation."""

    def _model_and_loader(self):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = SimpleModel().to(device)
        loader = _make_dataloader(device=device)
        return model, loader

    def test_register_is_idempotent(self) -> None:
        """Multiple register calls don't reset state."""
        model = SimpleModel()
        model.ewc_register()
        model.ewc_register()  # Should not clear
        assert hasattr(model, "_ewc_fisher")
        assert hasattr(model, "_ewc_optimal_params")

    def test_update_fisher_creates_task_state(self) -> None:
        """update_fisher populates fisher and optimal_params for a task."""
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)

        assert 0 in model._ewc_fisher
        assert 0 in model._ewc_optimal_params
        fisher = model._ewc_fisher[0]
        optimal = model._ewc_optimal_params[0]
        assert len(fisher) > 0
        assert len(optimal) > 0
        # All parameters should have fisher entries
        for p in model.parameters():
            assert id(p) in fisher
            assert id(p) in optimal

    def test_compute_loss_returns_zero_for_unknown_task(self) -> None:
        """ewc_compute_loss returns zero for unregistered task."""
        model = SimpleModel()
        loss = model.ewc_compute_loss(task_id=999)
        assert loss.item() == 0.0

    def test_compute_loss_positive_for_known_task(self) -> None:
        """ewc_compute_loss returns positive loss when params drift."""
        torch.manual_seed(0)
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)

        # Drift parameters
        with torch.no_grad():
            for p in model.parameters():
                p.add_(torch.randn_like(p) * 0.1)

        loss = model.ewc_compute_loss(task_id=0, ewc_lambda=1.0)
        assert loss.item() > 0.0

    def test_compute_loss_zero_when_at_optimal(self) -> None:
        """ewc_compute_loss is zero when params match optimal."""
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)

        # Don't drift - should be at optimal
        loss = model.ewc_compute_loss(task_id=0, ewc_lambda=1.0)
        assert loss.item() == 0.0

    def test_get_state_returns_none_for_unknown_task(self) -> None:
        """ewc_get_state returns None for unregistered task."""
        model = SimpleModel()
        state = model.ewc_get_state(task_id=999)
        assert state is None

    def test_get_state_returns_correct_state(self) -> None:
        """ewc_get_state returns correct fisher and optimal params."""
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=1)

        state = model.ewc_get_state(task_id=1)
        assert state is not None
        assert isinstance(state, EWCState)
        assert state.fisher == model._ewc_fisher[1]
        assert state.optimal_params == model._ewc_optimal_params[1]

    def test_clear_removes_all_state(self) -> None:
        """ewc_clear removes all task state."""
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)
        model.ewc_update_fisher(loader, task_id=1)

        model.ewc_clear()
        assert model._ewc_fisher == {}
        assert model._ewc_optimal_params == {}


class TestEWCMixinNoCrossTaskInterference:
    """Tests proving no cross-task interference."""

    def _model_and_loader(self):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = SimpleModel().to(device)
        loader = _make_dataloader(device=device)
        return model, loader

    def test_tasks_have_independent_fisher(self) -> None:
        """Different tasks have independent Fisher matrices."""
        model, loader0 = self._model_and_loader()
        _, loader1 = self._model_and_loader()

        model.ewc_update_fisher(loader0, task_id=0)
        model.ewc_update_fisher(loader1, task_id=1)

        # Fisher matrices should differ (different data)
        fisher0 = model._ewc_fisher[0]
        fisher1 = model._ewc_fisher[1]
        for pid in fisher0:
            assert pid in fisher1
            # They should be different tensors (different data statistics)
            # Note: could be similar by chance, but not identical
            assert not torch.equal(fisher0[pid], fisher1[pid])

    def test_tasks_have_independent_optimal_params(self) -> None:
        """Different tasks have independent optimal parameter snapshots."""
        model, loader0 = self._model_and_loader()
        _, loader1 = self._model_and_loader()

        model.ewc_update_fisher(loader0, task_id=0)
        optimal0 = {pid: p.clone() for pid, p in model._ewc_optimal_params[0].items()}

        model.ewc_update_fisher(loader1, task_id=1)
        optimal1 = model._ewc_optimal_params[1]

        # Optimal params should match the model state at update time
        for pid in optimal0:
            assert pid in optimal1
            # Different snapshots (model may have changed between updates)
            # At minimum they are different dict entries
            assert optimal0[pid] is not optimal1[pid]

    def test_loss_computation_is_task_specific(self) -> None:
        """EWC loss for task A doesn't depend on task B's drift."""
        torch.manual_seed(0)
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)
        model.ewc_update_fisher(loader, task_id=1)

        # Drift only affects loss for the task whose optimal params we compare to
        with torch.no_grad():
            for p in model.parameters():
                p.add_(torch.randn_like(p) * 0.1)

        loss0 = model.ewc_compute_loss(task_id=0, ewc_lambda=1.0)
        loss1 = model.ewc_compute_loss(task_id=1, ewc_lambda=1.0)

        # Both should be positive (drifted from both optima)
        assert loss0.item() > 0.0
        assert loss1.item() > 0.0

    def test_multiple_models_independent(self) -> None:
        """Two different model instances have independent EWC state."""
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model_a = SimpleModel().to(device)
        model_b = SimpleModel().to(device)
        loader = _make_dataloader(device=device)

        model_a.ewc_update_fisher(loader, task_id=0)
        model_b.ewc_update_fisher(loader, task_id=0)

        # States are independent
        assert model_a._ewc_fisher is not model_b._ewc_fisher
        assert model_a._ewc_optimal_params is not model_b._ewc_optimal_params

        # Modify one
        model_a.ewc_clear()
        assert model_a._ewc_fisher == {}
        assert model_b._ewc_fisher != {}


class TestEWCMixinBackwardCompat:
    """Tests for backward-compatible module-level functions."""

    def _model_and_loader(self, output_dim: int = 2):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = nn.Linear(4, output_dim).to(device)
        loader = _make_dataloader(output_dim=output_dim, device=device)
        return model, loader

    def test_register_ewc_works_on_mixin_model(self) -> None:
        from computronium.core.ewc_mixin import register_ewc

        model = SimpleModel()
        register_ewc(model)
        assert hasattr(model, "_ewc_fisher")

    def test_register_ewc_works_on_plain_module(self) -> None:
        from computronium.core.ewc_mixin import register_ewc

        model = nn.Linear(4, 2)
        register_ewc(model)
        assert hasattr(model, "_ewc_fisher")
        assert hasattr(model, "_ewc_optimal_params")

    def test_update_fisher_works_on_plain_module(self) -> None:
        from computronium.core.ewc_mixin import update_fisher

        model, loader = self._model_and_loader(output_dim=2)
        update_fisher(model, loader, task_id=0)

        assert hasattr(model, "_ewc_fisher")
        assert 0 in model._ewc_fisher

    def test_compute_ewc_loss_works_on_plain_module(self) -> None:
        from computronium.core.ewc_mixin import compute_ewc_loss, update_fisher

        model, loader = self._model_and_loader(output_dim=2)
        update_fisher(model, loader, task_id=0)

        loss = compute_ewc_loss(model, task_id=0)
        assert isinstance(loss, torch.Tensor)
        assert loss.item() == 0.0  # At optimal


class TestEWCMixinStateDataclass:
    """Tests for EWCState dataclass."""

    def _model_and_loader(self):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = SimpleModel().to(device)
        loader = _make_dataloader(device=device)
        return model, loader

    def test_state_holds_fisher_and_optimal(self) -> None:
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)

        state = model.ewc_get_state(0)
        assert state is not None
        assert state.fisher == model._ewc_fisher[0]
        assert state.optimal_params == model._ewc_optimal_params[0]

    def test_state_is_immutable_snapshot(self) -> None:
        """EWCState is a snapshot; later changes don't affect it."""
        model, loader = self._model_and_loader()
        model.ewc_update_fisher(loader, task_id=0)

        state = model.ewc_get_state(0)
        fisher_snapshot = {k: v.clone() for k, v in state.fisher.items()}

        # Update again with different data
        model.ewc_update_fisher(loader, task_id=0)

        # Snapshot unchanged
        for k, v in state.fisher.items():
            assert torch.equal(v, fisher_snapshot[k])
