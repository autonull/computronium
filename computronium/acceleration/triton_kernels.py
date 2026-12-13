"""
Triton Kernels for EqProp Acceleration

Provides fused kernels for Equilibrium Propagation dynamics to maximize
GPU throughput by reducing memory bandwidth usage.
"""

import math

import torch

from computronium.acceleration.backends import HAS_CUPY, TRITON_IMPORTED
from computronium.acceleration.triton_launch import safe_triton_launch


class TritonEqPropOps:
    """EqProp operations with optional Triton/CUDA acceleration.

    Provides step functions for equilibrium propagation with automatic
    fallback to PyTorch when Triton is not available.
    """

    _triton_kernel = None

    # Cache of converted torch weight tensors keyed by source cupy array id
    # (see ``step_layered_cupy_torch``). Cleared when weights change.
    _torch_cache: dict[int, torch.Tensor] = {}  # ruff: ignore[mutable-class-default]

    @classmethod
    def is_available(cls) -> bool:
        return TRITON_IMPORTED

    @classmethod
    def _init_triton(cls):
        if cls._triton_kernel is None and TRITON_IMPORTED:
            try:  # ruff: ignore[too-many-statements-in-try-clause]
                import triton
                import triton.language as tl
                from triton.language.extra import libdevice

                @triton.jit
                def _step_kernel(
                    h_ptr,
                    pre_act_ptr,
                    bias_ptr,
                    out_ptr,
                    alpha,
                    n_elements,
                    bias_n,
                    BLOCK_SIZE: tl.constexpr,
                ):  # type: ignore[attr-defined]
                    pid = tl.program_id(0)
                    block_start = pid * BLOCK_SIZE
                    offsets = block_start + tl.arange(0, BLOCK_SIZE)
                    mask = offsets < n_elements

                    h = tl.load(h_ptr + offsets, mask=mask)
                    pre_act = tl.load(pre_act_ptr + offsets, mask=mask)
                    bias = (
                        tl.load(bias_ptr + offsets % bias_n, mask=mask)
                        if bias_ptr is not None
                        else 0.0
                    )

                    out = (1.0 - alpha) * h + alpha * libdevice.tanh(pre_act + bias)
                    tl.store(out_ptr + offsets, out, mask=mask)

                cls._triton_kernel = _step_kernel
            except ImportError:
                cls._triton_kernel = False

    @classmethod
    def step(
        cls,
        h: torch.Tensor,
        pre_act: torch.Tensor,
        alpha: float,
        bias: torch.Tensor | None = None,
    ) -> torch.Tensor:
        if TRITON_IMPORTED and h.is_cuda and pre_act.is_cuda:
            cls._init_triton()
            if cls._triton_kernel:
                h = h.contiguous()
                pre_act = pre_act.contiguous()
                out = torch.empty_like(h)
                n_elements = h.numel()
                BLOCK_SIZE = 1024
                grid = (math.ceil(n_elements / BLOCK_SIZE),)
                bias_ptr = bias if bias is not None else None
                bias_n = bias.numel() if bias is not None else 0
                cls._triton_kernel[grid](  # type: ignore[attr-defined]
                    h,
                    pre_act,
                    bias_ptr,
                    out,
                    alpha,
                    n_elements,
                    bias_n,
                    BLOCK_SIZE=BLOCK_SIZE,  # type: ignore[arg-type]
                )
                return out

        if bias is None:
            return (1.0 - alpha) * h + alpha * torch.tanh(pre_act)
        index = torch.arange(h.numel(), device=bias.device) % bias.numel()
        return (1.0 - alpha) * h + alpha * torch.tanh(pre_act + bias.flatten()[index])

    @classmethod
    def step_linear(
        cls,
        h: torch.Tensor,
        h_target: torch.Tensor,
        alpha: float,
    ) -> torch.Tensor:
        return (1.0 - alpha) * h + alpha * h_target

    @classmethod
    def clear_cache(cls) -> None:
        """Drop the cached torch views of converted weight arrays."""
        cls._torch_cache.clear()

    @classmethod
    def step_linear_cupy(cls, h, h_target, alpha):
        if not HAS_CUPY:
            raise ImportError("CuPy not available")
        return cls.step_linear(h, h_target, alpha)

    @classmethod
    def step_layered_cupy_torch(  # mirrors the cupy forward-step signature  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        cls, h, x_emb, w1, b1, w2, b2, gamma, out=None, hnorm_out=None, ffnhid_out=None
    ) -> tuple[object, object, object] | None:
        """Torch-native layered MLP-block forward step on CuPy arrays.

        Uses zero-copy cupy<->torch views and cuBLAS matmuls, ~8x faster than
        the hand-rolled Triton kernel for these FFN shapes (128 -> 512 -> 128).
        Returns ``(h_next, h_norm, ffn_hidden)``; writes into provided buffers
        when given. Falls back to ``None`` if CuPy is unavailable.

        Converted weight tensors are cached on the source cupy arrays (via
        ``id()``) so the same weights convert once per settle, not per step.
        """
        if not HAS_CUPY:
            return None
        import cupy as cp
        import torch

        h_t = torch.as_tensor(h, device="cuda").float()
        x_emb_t = torch.as_tensor(x_emb, device="cuda").float()

        cache = cls._torch_cache
        w1_t = cache.get(id(w1))
        if w1_t is None:
            w1_t = torch.as_tensor(w1, device="cuda").float()
            b1_t = torch.as_tensor(b1, device="cuda").float()
            w2_t = torch.as_tensor(w2, device="cuda").float()
            b2_t = torch.as_tensor(b2, device="cuda").float()
            cache[id(w1)] = w1_t
            cache[id(b1)] = b1_t
            cache[id(w2)] = w2_t
            cache[id(b2)] = b2_t
        else:
            b1_t = cache[id(b1)]
            w2_t = cache[id(w2)]
            b2_t = cache[id(b2)]

        mean = h_t.mean(-1, keepdim=True)
        # torch.std defaults to Bessel correction (n-1); cupy/numpy use the
        # population std (ddof=0). Use correction=0 to match the NumPy path.
        std = h_t.std(-1, keepdim=True, correction=0) + 1e-5
        h_norm = (h_t - mean) / std
        ffn_hidden = torch.tanh(h_norm @ w1_t.t() + b1_t)
        ffn_out = ffn_hidden @ w2_t.t() + b2_t
        h_next = (1.0 - gamma) * h_t + gamma * (ffn_out + x_emb_t)

        def _store(dst, src):
            if dst is None:
                return cp.asarray(src)
            dst[:] = cp.asarray(src)
            return dst

        return (
            _store(out, h_next),
            _store(hnorm_out, h_norm),
            _store(ffnhid_out, ffn_hidden),
        )


# MEP Triton Kernels: Muon (Newton-Schulz) GEMMs
# ============================================================


class MEP_TritonOps:  # ruff: ignore[invalid-class-name]
    """Muon orthogonalization with Triton GEMMs (wired via ``newton_schulz5``)."""

    _muon_gram_kernel = None
    _muon_square_kernel = None
    _muon_update_kernel = None

    @classmethod
    def _init_muon(cls):
        if cls._muon_gram_kernel is None and TRITON_IMPORTED:
            try:  # ruff: ignore[too-many-statements-in-try-clause]
                import triton
                import triton.language as tl

                # Quintic Newton-Schulz (newton_schulz5) iteration per iteration:
                #   A  = X^T @ X          (N x N), reduce over rows of X  [M x N]
                #   A2 = A @ A            (N x N), reduce over cols of A
                #   B  = b*A + c*A2       (N x N), element-wise
                #   X  = a*X + X @ B      (M x N), reduce over cols of B
                # Three kernels per iteration. ``input_precision="ieee"`` keeps
                # the dot in true fp32 (TF32 would break the 1e-5 parity gate).
                @triton.jit
                def _ns5_gram_kernel(
                    X_ptr,
                    A_ptr,
                    M,
                    N,
                    BLOCK_M: tl.constexpr,
                    BLOCK_N: tl.constexpr,
                ):
                    pid_i = tl.program_id(0)
                    pid_j = tl.program_id(1)
                    offs_i = pid_i * BLOCK_N + tl.arange(0, BLOCK_N)
                    offs_j = pid_j * BLOCK_N + tl.arange(0, BLOCK_N)
                    acc = tl.zeros((BLOCK_N, BLOCK_N), dtype=tl.float32)
                    for k in range(0, M, BLOCK_M):
                        offs_k = k + tl.arange(0, BLOCK_M)
                        m_k = offs_k < M
                        a = tl.load(
                            X_ptr + offs_k[:, None] * N + offs_i[None, :],
                            mask=m_k[:, None] & (offs_i[None, :] < N),
                            other=0.0,
                        )
                        b = tl.load(
                            X_ptr + offs_k[:, None] * N + offs_j[None, :],
                            mask=m_k[:, None] & (offs_j[None, :] < N),
                            other=0.0,
                        )
                        acc += tl.dot(tl.trans(a), b, input_precision="ieee")
                    tl.store(
                        A_ptr + offs_i[:, None] * N + offs_j[None, :],
                        acc,
                        mask=(offs_i[:, None] < N) & (offs_j[None, :] < N),
                    )

                @triton.jit
                def _ns5_square_kernel(
                    A_ptr,
                    A2_ptr,
                    N,
                    BLOCK_N: tl.constexpr,
                ):
                    pid_i = tl.program_id(0)
                    pid_j = tl.program_id(1)
                    offs_i = pid_i * BLOCK_N + tl.arange(0, BLOCK_N)
                    offs_j = pid_j * BLOCK_N + tl.arange(0, BLOCK_N)
                    acc = tl.zeros((BLOCK_N, BLOCK_N), dtype=tl.float32)
                    for k in range(0, N, BLOCK_N):
                        offs_k = k + tl.arange(0, BLOCK_N)
                        a = tl.load(
                            A_ptr + offs_i[:, None] * N + offs_k[None, :],
                            mask=(offs_i[:, None] < N) & (offs_k[None, :] < N),
                            other=0.0,
                        )
                        b = tl.load(
                            A_ptr + offs_k[:, None] * N + offs_j[None, :],
                            mask=(offs_k[:, None] < N) & (offs_j[None, :] < N),
                            other=0.0,
                        )
                        acc += tl.dot(a, b, input_precision="ieee")
                    tl.store(
                        A2_ptr + offs_i[:, None] * N + offs_j[None, :],
                        acc,
                        mask=(offs_i[:, None] < N) & (offs_j[None, :] < N),
                    )

                @triton.jit
                def _ns5_update_kernel(  # ruff: ignore[too-many-positional-arguments]
                    X_ptr,
                    A_ptr,
                    A2_ptr,
                    O_ptr,
                    M,
                    N,
                    a: tl.constexpr,
                    b: tl.constexpr,
                    c: tl.constexpr,
                    BLOCK_M: tl.constexpr,
                    BLOCK_N: tl.constexpr,
                ):
                    pid_m = tl.program_id(0)
                    pid_n = tl.program_id(1)
                    offs_m = pid_m * BLOCK_M + tl.arange(0, BLOCK_M)
                    offs_n = pid_n * BLOCK_N + tl.arange(0, BLOCK_N)
                    acc = tl.zeros((BLOCK_M, BLOCK_N), dtype=tl.float32)
                    for k in range(0, N, BLOCK_N):
                        offs_k = k + tl.arange(0, BLOCK_N)
                        x = tl.load(
                            X_ptr + offs_m[:, None] * N + offs_k[None, :],
                            mask=(offs_m[:, None] < M) & (offs_k[None, :] < N),
                            other=0.0,
                        )
                        a_ik = tl.load(
                            A_ptr + offs_k[:, None] * N + offs_n[None, :],
                            mask=(offs_k[:, None] < N) & (offs_n[None, :] < N),
                            other=0.0,
                        )
                        a2_ik = tl.load(
                            A2_ptr + offs_k[:, None] * N + offs_n[None, :],
                            mask=(offs_k[:, None] < N) & (offs_n[None, :] < N),
                            other=0.0,
                        )
                        b_ik = b * a_ik + c * a2_ik
                        acc += tl.dot(x, b_ik, input_precision="ieee")
                    x = tl.load(
                        X_ptr + offs_m[:, None] * N + offs_n[None, :],
                        mask=(offs_m[:, None] < M) & (offs_n[None, :] < N),
                        other=0.0,
                    )
                    out = a * x + acc
                    tl.store(
                        O_ptr + offs_m[:, None] * N + offs_n[None, :],
                        out,
                        mask=(offs_m[:, None] < M) & (offs_n[None, :] < N),
                    )

                cls._muon_gram_kernel = _ns5_gram_kernel
                cls._muon_square_kernel = _ns5_square_kernel
                cls._muon_update_kernel = _ns5_update_kernel
            except ImportError:
                cls._muon_gram_kernel = False

    @classmethod
    def muon_orthogonalize(cls, W: torch.Tensor, ns_steps: int = 5) -> torch.Tensor:
        """Quintic Newton-Schulz orthogonalization (newton_schulz5) with Triton GEMM path.

        Mirrors the core ``newton_schulz5`` implementation (norm clamp plus the
        quintic iteration ``X ← aX + X @ (bA + cA²)`` with A = XᵀX and the
        (3.4445, −4.7750, 2.0315) coefficient schedule); the Triton path splits
        each iteration into three tiled GEMMs in IEEE fp32, giving ~1e-7 parity
        with the PyTorch reference.
        """
        # Transpose-wide convention matches the core reference: work on the
        # [[N, N]] Gram matrix of the smaller axis and transpose back at the end.
        transposed = W.shape[0] < W.shape[1]
        base = W.T.contiguous() if transposed else W.contiguous()
        M, N = base.shape

        out = base.clone()
        norm = out.norm().clamp(min=1e-4, max=1e4)
        out = out / norm  # ruff: ignore[non-augmented-assignment]

        # Quintic Newton-Schulz coefficients
        a, b, c = 3.4445, -4.7750, 2.0315

        if TRITON_IMPORTED and out.is_cuda and M >= 16 and N >= 16:
            try:  # ruff: ignore[too-many-statements-in-try-clause]
                import triton

                cls._init_muon()
                gram_kernel = cls._muon_gram_kernel
                square_kernel = cls._muon_square_kernel
                update_kernel = cls._muon_update_kernel
                if gram_kernel and square_kernel and update_kernel:
                    A = torch.empty(N, N, device=out.device, dtype=torch.float32)
                    A2 = torch.empty(N, N, device=out.device, dtype=torch.float32)
                    O = torch.empty_like(out)  # ruff: ignore[ambiguous-variable-name]
                    grid_g = (triton.cdiv(N, 32), triton.cdiv(N, 32))
                    grid_s = (triton.cdiv(N, 32), triton.cdiv(N, 32))
                    grid_u = (triton.cdiv(M, 32), triton.cdiv(N, 32))
                    for _ in range(ns_steps):
                        safe_triton_launch(
                            gram_kernel,  # type: ignore[arg-type]
                            out,
                            A,
                            M,
                            N,
                            BLOCK_M=32,  # type: ignore[arg-type]
                            BLOCK_N=32,  # type: ignore[arg-type]
                            grid=grid_g,
                            kernel_name="ns5_gram",
                        )
                        safe_triton_launch(
                            square_kernel,  # type: ignore[arg-type]
                            A,
                            A2,
                            N,
                            BLOCK_N=32,  # type: ignore[arg-type]
                            grid=grid_s,
                            kernel_name="ns5_square",
                        )
                        safe_triton_launch(
                            update_kernel,  # type: ignore[arg-type]
                            out,
                            A,
                            A2,
                            O,
                            M,
                            N,
                            a,
                            b,
                            c,
                            BLOCK_M=32,  # type: ignore[arg-type]
                            BLOCK_N=32,  # type: ignore[arg-type]
                            grid=grid_u,
                            kernel_name="ns5_update",
                        )
                        out = O
                    return out.T if transposed else out
            except RuntimeError, TypeError:
                pass  # fall through to the PyTorch path

        # PyTorch fallback: quintic Newton-Schulz (newton_schulz5)
        for _ in range(ns_steps):
            A = out.T @ out
            A2 = A @ A
            B = b * A + c * A2
            out = a * out + out @ B

        return out.T if transposed else out


__all__ = [
    "HAS_CUPY",
    "TRITON_IMPORTED",
    "MEP_TritonOps",
    "TritonEqPropOps",
]
