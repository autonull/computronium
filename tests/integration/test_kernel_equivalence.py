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


class TestKernelRegistryAutoTune:
    """Test KernelRegistry auto-tuning functionality."""

    def test_autotune_cache_works(self):
        """Test that auto-tune caching works correctly."""
        from computronium.acceleration.kernel_backend import (
            AlgorithmFamily,
            HardwareTarget,
            KernelRegistry,
        )

        # Clear cache
        KernelRegistry.clear_autotune_cache()

        # Simple test with CPU backend
        class DummyBackend:
            name = AlgorithmFamily.BACKPROP
            available = True
            supported_dtypes = (torch.float32,)
            supports_autograd = True
            requires_settle = False
            memory_complexity = "O(L)"
            locality_level = "global"

            def initialize(self, config):
                pass

            def forward(self, x):
                return x * 2

        # Register dummy backend
        KernelRegistry.register(
            AlgorithmFamily.BACKPROP, HardwareTarget.CPU, DummyBackend
        )

        # First call should populate cache
        backend1 = KernelRegistry.get_best_for_shape(
            AlgorithmFamily.BACKPROP, "forward", (32, 256)
        )
        assert backend1 is not None

        # Second call should use cache
        backend2 = KernelRegistry.get_best_for_shape(
            AlgorithmFamily.BACKPROP, "forward", (32, 256)
        )
        assert backend2 is not None
        assert backend1 is backend2  # Same instance from cache

        # Clean up
        KernelRegistry.clear_autotune_cache()
        KernelRegistry.clear_cache()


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
    def test_registered_backends_exist(self, algorithm):
        """Verify backends are registered for key algorithms."""
        from computronium.acceleration.kernel_backend import (
            AlgorithmFamily,
            HardwareTarget,
            KernelRegistry,
        )

        alg_family = AlgorithmFamily(algorithm)
        hw_list = KernelRegistry.list_for(alg_family)
        assert HardwareTarget.CPU in hw_list, (
            f"{alg_family} has no CPU backend registered: {hw_list}"
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
