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

    # ── fused layered MLP-block forward step ─────────────────────────────────
    # Computes h_next = (1-gamma)*h + gamma*(ffn_out + x_emb) with layernorm,
    # W1, tanh, W2 in one launch (the NumPy path issues ~6 separate cupy ops
    # per settle step). For these FFN shapes the torch-native path
    # (``step_layered_cupy_torch``) is ~8x faster, so it is preferred on GPU;
    # this Triton kernel remains as a fused alternative.
    _layered_kernel = None

    @classmethod
    def _init_layered(cls):
        if cls._layered_kernel is None and TRITON_IMPORTED:
            import triton
            import triton.language as tl
            from triton.language.extra import libdevice

            @triton.jit
            def _layered_step_kernel(  # ruff: ignore[too-many-arguments, too-many-locals, too-many-positional-arguments]
                h_ptr,
                x_emb_ptr,
                w1_ptr,
                b1_ptr,
                w2_ptr,
                b2_ptr,
                out_ptr,
                hnorm_ptr,
                ffnhid_ptr,
                gamma,
                M,
                K: tl.constexpr,
                H: tl.constexpr,
                BLOCK_M: tl.constexpr,
                BLOCK_H: tl.constexpr,
            ):
                pid = tl.program_id(0)
                offs_m = pid * BLOCK_M + tl.arange(0, BLOCK_M)
                mask_m = offs_m < M
                offs_k = tl.arange(0, K)

                # Load h and x_emb tiles (BLOCK_M, K)
                h = tl.load(
                    h_ptr + offs_m[:, None] * K + offs_k[None, :],
                    mask=mask_m[:, None],
                    other=0.0,
                )
                x_emb = tl.load(
                    x_emb_ptr + offs_m[:, None] * K + offs_k[None, :],
                    mask=mask_m[:, None],
                    other=0.0,
                )

                # LayerNorm over K (per row)
                mean = tl.sum(h, axis=1) / K
                h_centered = h - mean[:, None]
                var = tl.sum(h_centered * h_centered, axis=1) / K
                std = tl.sqrt(var + 1e-5)
                h_norm = h_centered / std[:, None]
                tl.store(
                    hnorm_ptr + offs_m[:, None] * K + offs_k[None, :],
                    h_norm,
                    mask=mask_m[:, None],
                )

                # FFN in H chunks so the weight tiles stay inside shared
                # memory (the whole H x K block overflowed a 101 KB limit at
                # H=512, K=128).
                b2 = tl.load(b2_ptr + offs_k)
                ffn_out = tl.zeros((BLOCK_M, K), dtype=tl.float32)
                for start_h in range(0, H, BLOCK_H):
                    offs_h = start_h + tl.arange(0, BLOCK_H)
                    mask_h = offs_h < H
                    w1 = tl.load(
                        w1_ptr + offs_h[:, None] * K + offs_k[None, :],
                        mask=mask_h[:, None],
                        other=0.0,
                    )
                    b1 = tl.load(b1_ptr + offs_h, mask=mask_h, other=0.0)
                    ffn = tl.dot(h_norm, tl.trans(w1), input_precision="ieee")
                    ffn = libdevice.tanh(ffn + b1[None, :])
                    tl.store(
                        ffnhid_ptr + offs_m[:, None] * H + offs_h[None, :],
                        ffn,
                        mask=mask_m[:, None] & mask_h[None, :],
                    )
                    w2 = tl.load(
                        w2_ptr + offs_k[None, :] * H + offs_h[:, None],
                        mask=mask_h[:, None],
                        other=0.0,
                    )
                    ffn_out += tl.dot(ffn, w2, input_precision="ieee")

                ffn_out += b2[None, :]

                # h_next = (1-gamma)*h + gamma*(ffn_out + x_emb)
                h_next = (1.0 - gamma) * h + gamma * (ffn_out + x_emb)
                tl.store(
                    out_ptr + offs_m[:, None] * K + offs_k[None, :],
                    h_next,
                    mask=mask_m[:, None],
                )

            cls._layered_kernel = _layered_step_kernel

    @classmethod
    def step_layered_cupy(  # ruff: ignore[too-many-arguments, too-many-locals, too-many-positional-arguments]
        cls,
        h,
        x_emb,
        w1,
        b1,
        w2,
        b2,
        gamma,
        out=None,
        hnorm_out=None,
        ffnhid_out=None,
    ) -> tuple[object, object, object] | None:
        """Fused layered MLP-block forward step on CuPy arrays.

        Computes ``(h_next, h_norm, ffn_hidden)`` in a single launch (the NumPy
        path needs all three for the contrastive Hebbian update). Writes into
        ``out``/``hnorm_out``/``ffnhid_out`` when provided and returns them;
        returns ``None`` if Triton is unavailable.
        """
        if not (HAS_CUPY and TRITON_IMPORTED):
            return None
        cls._init_layered()
        if cls._layered_kernel is None:
            return None
        import cupy as cp
        import torch

        # Zero-copy device-to-device views: cupy arrays and torch CUDA tensors
        # share backing memory (no host round-trip), so the settle loop stays on
        # device. Weights are float64 in cupy; view + cast to float32 for Triton.
        h_t = torch.as_tensor(h, device="cuda").float()
        x_emb_t = torch.as_tensor(x_emb, device="cuda").float()
        w1_t = torch.as_tensor(w1, device="cuda").float()
        b1_t = torch.as_tensor(b1, device="cuda").float()
        w2_t = torch.as_tensor(w2, device="cuda").float()
        b2_t = torch.as_tensor(b2, device="cuda").float()

        M, K = h_t.shape
        H = w1_t.shape[0]
        BLOCK_M = 16
        BLOCK_H = 32

        out_t = torch.empty_like(h_t)
        hnorm_t = torch.empty_like(h_t)
        ffnhid_t = torch.empty((M, H), device="cuda", dtype=torch.float32)
        grid = ((M + BLOCK_M - 1) // BLOCK_M,)
        cls._layered_kernel[grid](
            h_t,
            x_emb_t,
            w1_t,
            b1_t,
            w2_t,
            b2_t,
            out_t,
            hnorm_t,
            ffnhid_t,
            gamma,
            M,
            K=K,  # type: ignore[arg-type]
            H=H,  # type: ignore[arg-type]
            BLOCK_M=BLOCK_M,  # type: ignore[arg-type]
            BLOCK_H=BLOCK_H,  # type: ignore[arg-type]
        )

        def _store(dst, src):
            if dst is None:
                return cp.asarray(src)
            dst[:] = cp.asarray(src)
            return dst

        h_next = _store(out, out_t)
        h_norm = _store(hnorm_out, hnorm_t)
        ffn_hidden = _store(ffnhid_out, ffnhid_t)
        return h_next, h_norm, ffn_hidden


# ============================================================
# MEP Triton Kernels: Muon/Dion/Fisher + EP Settle
# ============================================================


class MEP_TritonOps:  # ruff: ignore[invalid-class-name]
    """MEP operations with Triton acceleration.

    Provides fused kernels for Muon orthogonalization, Dion low-rank update,
    Fisher whitening, and EP settling with automatic fallback to PyTorch.
    """

    _muon_gram_kernel = None
    _muon_square_kernel = None
    _muon_update_kernel = None
    _dion_kernel = None
    _fisher_kernel = None
    _ep_settle_kernel = None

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

    @classmethod
    def _init_dion(cls):
        # A fill of the randomized-SVD subspace involves global reductions
        # (QR / orthogonalization) that do not fit Triton's tile model; the
        # ``torch.svd_lowrank`` primitive already dispatches to cuSOLVER on
        # CUDA, so ``dion_update`` stays torch-level. The flag is kept ``False``
        # so the API surface mirrors ``_init_muon``/``_init_fisher``.
        cls._dion_kernel = False

    @classmethod
    def dion_update(
        cls, W: torch.Tensor, rank: int | None = None, rank_frac: float = 0.25
    ) -> torch.Tensor:
        """Low-rank SVD update (randomized subspace) with Triton-compatible device handling.

        Returns the scale-invariant low-rank factor ``U @ V^T`` (all singular
        values replaced by 1), matching the ``DionUpdate`` strategy reference.
        ``torch.svd_lowrank`` is the same randomized-SVD primitive the strategy
        reference uses, so parity is exact and the subspace gate (>.99) holds
        by construction; Triton would only reimplement its internal GEMMs.
        """
        # Torch.linalg dispatches to cuSOLVER on CUDA; keeping this one call
        # means no information is lost vs a fused kernel.
        out_dim, in_dim = W.shape
        if rank is None:
            rank = max(1, int(min(out_dim, in_dim) * rank_frac))

        U, _, V = torch.svd_lowrank(W, q=rank)
        return U @ V.T

    @classmethod
    def _init_fisher(cls):
        if cls._fisher_kernel is None and TRITON_IMPORTED:
            try:  # ruff: ignore[too-many-statements-in-try-clause]
                import triton
                import triton.language as tl

                @triton.jit
                def _fisher_kernel(
                    grad_ptr,
                    fisher_diag_ptr,
                    out_ptr,
                    damping,
                    n_elements: tl.constexpr,
                    BLOCK_SIZE: tl.constexpr,
                ):
                    """Diagonal Fisher whitening: grad / sqrt(fisher_diag + damping)"""
                    pid = tl.program_id(0)
                    offs = pid * BLOCK_SIZE + tl.arange(0, BLOCK_SIZE)
                    mask = offs < n_elements

                    grad = tl.load(grad_ptr + offs, mask=mask)
                    fisher = tl.load(fisher_diag_ptr + offs, mask=mask)

                    denom = tl.sqrt(fisher + damping)
                    out = grad / denom

                    tl.store(out_ptr + offs, out, mask=mask)

                cls._fisher_kernel = _fisher_kernel
            except ImportError:
                cls._fisher_kernel = False

    @classmethod
    def fisher_whiten(
        cls, grad: torch.Tensor, fisher_diag: torch.Tensor, damping: float = 1e-3
    ) -> torch.Tensor:
        """Diagonal Fisher preconditioning with Triton."""
        if TRITON_IMPORTED and grad.is_cuda and grad.numel() == fisher_diag.numel():
            cls._init_fisher()
            if cls._fisher_kernel:
                out = torch.empty_like(grad)
                n = grad.numel()
                BLOCK_SIZE = 1024
                grid = ((n + BLOCK_SIZE - 1) // BLOCK_SIZE,)
                safe_triton_launch(
                    cls._fisher_kernel,  # type: ignore[arg-type]
                    grad,
                    fisher_diag,
                    out,
                    damping,
                    n_elements=n,
                    BLOCK_SIZE=BLOCK_SIZE,  # type: ignore[arg-type]
                    grid=grid,
                    kernel_name="fisher_whiten",
                )
                return out

        return grad / torch.sqrt(fisher_diag + damping)

    @classmethod
    def _init_ep_settle(cls):
        if cls._ep_settle_kernel is None and TRITON_IMPORTED:
            try:  # ruff: ignore[too-many-statements-in-try-clause]
                import triton
                import triton.language as tl
                from triton.language.extra import libdevice

                @triton.jit
                def _ep_settle_kernel(  # ruff: ignore[too-many-arguments, too-many-locals, too-many-positional-arguments]
                    h_ptr,
                    x_emb_ptr,
                    W1_ptr,
                    b1_ptr,
                    W2_ptr,
                    b2_ptr,
                    out_ptr,
                    gamma,
                    steps: tl.constexpr,
                    M: tl.constexpr,
                    K: tl.constexpr,
                    H: tl.constexpr,
                    BLOCK_M: tl.constexpr,
                    BLOCK_H: tl.constexpr,
                ):
                    """Fused EP settle: LayerNorm -> W1 -> tanh -> W2 -> residual"""
                    pid = tl.program_id(0)
                    offs_m = pid * BLOCK_M + tl.arange(0, BLOCK_M)
                    mask_m = offs_m < M
                    offs_k = tl.arange(0, K)

                    # Load initial state
                    h = tl.load(
                        h_ptr + offs_m[:, None] * K + offs_k[None, :],
                        mask=mask_m[:, None],
                        other=0.0,
                    )
                    x_emb = tl.load(
                        x_emb_ptr + offs_m[:, None] * K + offs_k[None, :],
                        mask=mask_m[:, None],
                        other=0.0,
                    )
                    b2 = tl.load(b2_ptr + offs_k)

                    for _ in range(steps):
                        # LayerNorm
                        mean = tl.sum(h, axis=1) / K
                        h_centered = h - mean[:, None]
                        var = tl.sum(h_centered * h_centered, axis=1) / K
                        std = tl.sqrt(var + 1e-5)
                        h_norm = h_centered / std[:, None]

                        # FFN in H chunks so the weight tiles stay inside
                        # shared memory (the whole H x K block overflowed a
                        # 101 KB limit at H=512, K=128).
                        ffn_out = tl.zeros((BLOCK_M, K), dtype=tl.float32)
                        for start_h in range(0, H, BLOCK_H):
                            offs_h = start_h + tl.arange(0, BLOCK_H)
                            mask_h = offs_h < H
                            W1 = tl.load(
                                W1_ptr + offs_h[:, None] * K + offs_k[None, :],
                                mask=mask_h[:, None],
                                other=0.0,
                            )
                            b1 = tl.load(b1_ptr + offs_h, mask=mask_h, other=0.0)
                            ffn = tl.dot(h_norm, tl.trans(W1), input_precision="ieee")
                            ffn = libdevice.tanh(ffn + b1[None, :])
                            W2 = tl.load(
                                W2_ptr + offs_k[None, :] * H + offs_h[:, None],
                                mask=mask_h[:, None],
                                other=0.0,
                            )
                            ffn_out += tl.dot(ffn, W2, input_precision="ieee")

                        ffn_out += b2[None, :]

                        # Residual update
                        h = (1.0 - gamma) * h + gamma * (ffn_out + x_emb)

                    tl.store(
                        out_ptr + offs_m[:, None] * K + offs_k[None, :],
                        h,
                        mask=mask_m[:, None],
                    )

                cls._ep_settle_kernel = _ep_settle_kernel
            except ImportError:
                cls._ep_settle_kernel = False

    @classmethod
    def ep_settle(
        cls,
        h: torch.Tensor,
        x_emb: torch.Tensor,
        W1: torch.Tensor,
        b1: torch.Tensor,
        W2: torch.Tensor,
        b2: torch.Tensor,
        gamma: float = 1.0,
        steps: int = 30,
    ) -> torch.Tensor:
        """Fused EP settle with Triton acceleration."""
        if TRITON_IMPORTED and h.is_cuda and h.dim() == 2:
            cls._init_ep_settle()
            if cls._ep_settle_kernel:
                M, K = h.shape
                H = W1.shape[0]
                BLOCK_M = 16
                BLOCK_H = 32

                out = torch.empty_like(h)
                grid = ((M + BLOCK_M - 1) // BLOCK_M,)
                safe_triton_launch(
                    cls._ep_settle_kernel,  # type: ignore[arg-type]
                    h,
                    x_emb,
                    W1,
                    b1,
                    W2,
                    b2,
                    out,
                    gamma,
                    steps=steps,
                    M=M,  # type: ignore[arg-type]
                    K=K,  # type: ignore[arg-type]
                    H=H,  # type: ignore[arg-type]
                    BLOCK_M=BLOCK_M,  # type: ignore[arg-type]
                    BLOCK_H=BLOCK_H,  # type: ignore[arg-type]
                    grid=grid,
                    kernel_name="ep_settle",
                )
                return out

        # PyTorch fallback
        h = h.clone()
        for _ in range(steps):
            mean = h.mean(dim=-1, keepdim=True)
            std = h.std(dim=-1, keepdim=True, correction=0) + 1e-5
            h_norm = (h - mean) / std
            ffn_hidden = torch.tanh(h_norm @ W1.T + b1)
            ffn_out = ffn_hidden @ W2.T + b2
            h = (1.0 - gamma) * h + gamma * (ffn_out + x_emb)
        return h


__all__ = [
    "HAS_CUPY",
    "TRITON_IMPORTED",
    "MEP_TritonOps",
    "TritonEqPropOps",
]
