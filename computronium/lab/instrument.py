"""The instrument: a machine failure is not a verdict about a primitive.

A GPU allocation that cannot fit, a driver that cannot initialise, an
out-of-memory kill or a worker lost under shared load is the machine
refusing, not the primitive failing. :func:`cause_of` names that cause from
the observed failure, and the row's cause is the only place the matrix and the
queue read it (TODO128 R0).
"""

from __future__ import annotations

from typing import Final

__all__ = ["cause_of", "is_cuda_context_error", "is_instrument_text"]

#: The sticky context: a worker whose CUDA context an earlier assert
#: poisoned reports this on every later cell, which never runs an epoch
#: (measured on sweep128: 825 such rows after one trigger).
_STICKY_CONTEXT: Final = "Sticky error detected"
#: A device-side assert in the primitive's own kernels: the trigger row
#: is the primitive's verdict, and its context is gone afterwards.
_ASSERT_PHRASE: Final = "device-side assert triggered"

#: What a device failure looks like when it reaches the cell: the instrument
#: reports through messages, so this tuple is the one place it is read.
INSTRUMENT_TOKENS: Final[tuple[str, ...]] = (
    "CUBLAS_STATUS",
    "CUDNN_STATUS",
    "out of memory",
    "no CUDA-capable device",
    "driver shutting down",
    "Cannot re-initialize CUDA",
    _STICKY_CONTEXT,
)


def is_instrument_text(text: str) -> bool:
    """Whether a stored failure message names the machine, not the primitive.

    The read-time twin of :func:`cause_of`: rows stored before the typed
    cause existed carry ``runtime_error`` and the device's own words in
    their error text, so a re-read re-derives the instrument from the same
    token table (TODO128 B6).
    """
    return any(token in text for token in INSTRUMENT_TOKENS)


def is_cuda_context_error(text: str) -> bool:
    """Whether a row's error says its worker's CUDA context is gone.

    The trigger (a device-side assert in the primitive's own kernels)
    and its fallout (the sticky context every later cell inherits) both
    qualify: the pool discards the worker on either, so at most the
    trigger's own row is spent on a dead context.
    """
    return _ASSERT_PHRASE in text or _STICKY_CONTEXT in text


def cause_of(error: BaseException) -> str | None:
    """The instrument's cause when the failure is the device's, else ``None``.

    A device failure arrives as a message, not a type (a CUBLAS allocation
    error is a plain ``RuntimeError``); a torch allocation error or a
    ``MemoryError`` is the type that carries it. A CUDA fault in the
    primitive's own indexing is the primitive's: an illegal-memory-access
    stays ``None`` and lets the row's status speak, while a device-side
    assert is named ``runtime_error`` — the trigger is a verdict, and
    only its sticky fallout (checked first, through the instrument
    tokens) is the machine's.
    """
    import torch

    from computronium.experiment.schema.record import FailureCause

    if isinstance(error, torch.OutOfMemoryError | MemoryError) or is_instrument_text(
        str(error)
    ):
        return FailureCause.INSTRUMENT.value
    if _ASSERT_PHRASE in str(error):
        return FailureCause.RUNTIME_ERROR.value
    return None
