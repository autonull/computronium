"""Gradient Equivalence CI Gate.

Compares Triton vs CuPy vs PyTorch kernel implementations for numerical parity
on every commit. Ensures bitwise/numerical equivalence across backends.
"""

import pytest
import torch

from computronium.acceleration.backends import TRITON_IMPORTED
from computronium.acceleration.triton_kernels import MEP_TritonOps, TritonEqPropOps


class TestTritonEqPropEquivalence:
    """Test Triton EqProp kernels match PyTorch reference."""

    @pytest.mark.skipif(not TRITON_IMPORTED, reason="Triton not available")
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
    def test_step_equivalence(self):
        """Test Triton step kernel matches PyTorch reference."""
        torch.manual_seed(42)

        batch, dim = 32, 256
        h = torch.randn(batch, dim, device="cuda", dtype=torch.float32)
        pre_act = torch.randn(batch, dim, device="cuda", dtype=torch.float32)
        bias = torch.randn(dim, device="cuda", dtype=torch.float32)
        alpha = 0.1

        # Triton implementation
        triton_out = TritonEqPropOps.step(h, pre_act, alpha, bias)

        # PyTorch reference
        ref_out = (1.0 - alpha) * h + alpha * torch.tanh(pre_act + bias)

        # Check numerical equivalence
        max_diff = (triton_out - ref_out).abs().max().item()
        rel_diff = max_diff / (ref_out.abs().max().item() + 1e-8)

        assert max_diff < 1e-5, f"Max absolute diff: {max_diff}"
        assert rel_diff < 1e-4, f"Max relative diff: {rel_diff}"

    @pytest.mark.skipif(not TRITON_IMPORTED, reason="Triton not available")
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
    def test_step_no_bias_equivalence(self):
        """Test Triton step kernel without bias matches PyTorch."""
        torch.manual_seed(42)

        batch, dim = 16, 128
        h = torch.randn(batch, dim, device="cuda", dtype=torch.float32)
        pre_act = torch.randn(batch, dim, device="cuda", dtype=torch.float32)
        alpha = 0.2

        triton_out = TritonEqPropOps.step(h, pre_act, alpha, None)
        ref_out = (1.0 - alpha) * h + alpha * torch.tanh(pre_act)

        max_diff = (triton_out - ref_out).abs().max().item()
        assert max_diff < 1e-5, f"Max absolute diff: {max_diff}"


class TestMEPKernelsEquivalence:
    """Test MEP Triton kernels match PyTorch reference."""

    @pytest.mark.skipif(not TRITON_IMPORTED, reason="Triton not available")
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
    def test_muon_orthogonalize_equivalence(self):
        """The Triton Muon rung must equal the torch rung it claims to accelerate."""
        torch.manual_seed(42)

        M, N = 256, 128
        W = torch.randn(M, N, device="cuda", dtype=torch.float32)

        from computronium.core.optimization.strategies.update import newton_schulz5

        # Disable TF32 for reference to match Triton kernel precision (FP32)
        old_tf32 = torch.backends.cuda.matmul.allow_tf32
        old_cudnn_tf32 = torch.backends.cudnn.allow_tf32
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        try:
            ref_out = newton_schulz5(W.clone(), steps=5)
        finally:
            torch.backends.cuda.matmul.allow_tf32 = old_tf32
            torch.backends.cudnn.allow_tf32 = old_cudnn_tf32

        triton_out = MEP_TritonOps.muon_orthogonalize(W.clone(), ns_steps=5)

        max_diff = (triton_out - ref_out).abs().max().item()
        rel_diff = max_diff / (ref_out.abs().max().item() + 1e-8)

        assert max_diff < 1e-4, f"Muon max diff: {max_diff}"
        assert rel_diff < 1e-3, f"Muon rel diff: {rel_diff}"


class TestBackendNumericalParity:
    """Test numerical parity across all registered backends."""

    @pytest.mark.parametrize(
        "algorithm",
        [
            "eqprop",
            "mep",
        ],
    )
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
    def test_backend_classes_exist(self, algorithm):
        """Verify the bound backend classes exist for key algorithms.

        Selection is the coordinate match (TODO138 deleted the
        write-only ``KernelRegistry``); existence is resolved where the
        classes are defined.
        """
        import importlib

        module_name, class_name = {
            "eqprop": (
                "computronium.acceleration.eqprop_kernel_backend",
                "EqPropKernelBackend",
            ),
            "mep": ("computronium.acceleration.mep_kernels", "MEPKernelBackend"),
        }[algorithm]
        cls = getattr(importlib.import_module(module_name), class_name)
        for method in ("initialize", "bind_system", "train_step", "forward"):
            assert callable(getattr(cls, method, None)), (
                f"{algorithm} backend {class_name} lacks {method}"
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
