"""Parity lock — standalone AdaptiveFeedback re-projection logic.

Tests that the package's AdaptiveFeedback.update() matches the expected
re-projection formula: B := scale * W / ||W|| * sqrt(numel).
"""

from __future__ import annotations

import math

import pytest
import torch
from local_feedback import AdaptiveFeedback

FEEDBACK_SCALE = 0.1


def _adapt_feedback(
    feedback_weight: torch.Tensor,
    forward_weight: torch.Tensor,
    scale: float = FEEDBACK_SCALE,
) -> torch.Tensor:
    """Re-project feedback onto normalized forward weights (shape-safe).

    B := scale * W / ||W|| * sqrt(numel)
    """
    w_norm = forward_weight.norm()
    if w_norm == 0:
        return feedback_weight
    return (forward_weight / w_norm) * scale * math.sqrt(feedback_weight.numel())


def test_adaptive_feedback_reprojection_matches_formula() -> None:
    """Package update(lr=1) ≡ re-projection formula on identical weights."""
    for seed in range(3):
        torch.manual_seed(seed)
        fb = torch.randn(6, 5) * FEEDBACK_SCALE
        w = torch.randn(6, 5)

        package_fb = AdaptiveFeedback(5, 6, feedback_lr=1.0)
        package_fb.weight = fb.clone()
        package_fb.update(w)

        expected = _adapt_feedback(fb, w)

        assert package_fb.weight.shape == expected.shape
        assert torch.allclose(package_fb.weight, expected, atol=1e-6)
        assert package_fb.weight.norm().item() == pytest.approx(
            FEEDBACK_SCALE * math.sqrt(30), rel=1e-4
        )
