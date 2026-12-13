import pytest
import torch

from computronium.acceleration.triton_kernels import TritonEqPropOps

# Add project root to path


pytestmark = pytest.mark.gpu

# Define skip condition
skip_if_no_triton = pytest.mark.skipif(
    not TritonEqPropOps.is_available(), reason="Triton or CUDA not available"
)


class TestTritonKernel:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.batch_size = 32
        self.hidden_dim = 128
        self.alpha = 0.5
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.h = torch.randn(self.batch_size, self.hidden_dim, device=self.device)
        self.pre_act = torch.randn(self.batch_size, self.hidden_dim, device=self.device)
        self.bias = torch.randn(self.hidden_dim, device=self.device)

    def test_fallback_cpu(self):
        """Test the fallback logic on CPU."""
        if self.device.type != "cpu":
            pytest.skip("Test specific to CPU fallback")

        out = TritonEqPropOps.step(self.h, self.pre_act, self.alpha, self.bias)
        expected = (1 - self.alpha) * self.h + self.alpha * torch.tanh(
            self.pre_act + self.bias
        )
        assert torch.allclose(out, expected, atol=1e-5)

    @skip_if_no_triton
    def test_triton_match(self):
        """Test that Triton kernel matches PyTorch implementation."""
        # Run Triton
        out_triton = TritonEqPropOps.step(self.h, self.pre_act, self.alpha, self.bias)
        # Run PyTorch
        expected = (1 - self.alpha) * self.h + self.alpha * torch.tanh(
            self.pre_act + self.bias
        )
        assert torch.allclose(out_triton, expected, atol=1e-5)

    @skip_if_no_triton
    def test_no_bias_triton(self):
        """Test without bias (Triton)."""
        out_triton = TritonEqPropOps.step(self.h, self.pre_act, self.alpha, None)
        expected = (1 - self.alpha) * self.h + self.alpha * torch.tanh(self.pre_act)
        assert torch.allclose(out_triton, expected, atol=1e-5)

    def test_no_bias_cpu(self):
        if self.device.type != "cpu":
            pytest.skip("Test specific to CPU fallback")

        out = TritonEqPropOps.step(self.h, self.pre_act, self.alpha, None)
        expected = (1 - self.alpha) * self.h + self.alpha * torch.tanh(self.pre_act)
        assert torch.allclose(out, expected, atol=1e-5)
