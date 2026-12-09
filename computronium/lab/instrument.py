"""The instrument: a machine failure is not a verdict about a primitive.

A GPU allocation that cannot fit, a driver that cannot initialise, an
out-of-memory kill or a worker lost under shared load is the machine
refusing, not the primitive failing. :func:`cause_of` names that cause from
the observed failure, and the row's cause is the only place the matrix and the
queue read it (TODO128 R0).
"""

from __future__ import annotations

from typing import Final

__all__ = ["cause_of", "is_instrument_text"]

#: What a device failure looks like when it reaches the cell: the instrument
#: reports through messages, so this tuple is the one place it is read.
INSTRUMENT_TOKENS: Final[tuple[str, ...]] = (
    "CUBLAS_STATUS",
    "CUDNN_STATUS",
    "out of memory",
    "no CUDA-capable device",
    "driver shutting down",
    "Cannot re-initialize CUDA",
)


def is_instrument_text(text: str) -> bool:
    """Whether a stored failure message names the machine, not the primitive.

    The read-time twin of :func:`cause_of`: rows stored before the typed
    cause existed carry ``runtime_error`` and the device's own words in
    their error text, so a re-read re-derives the instrument from the same
    token table (TODO128 B6).
    """
    return any(token in text for token in INSTRUMENT_TOKENS)


def cause_of(error: BaseException) -> str | None:
    """The instrument's cause when the failure is the device's, else ``None``.

    A device failure arrives as a message, not a type (a CUBLAS allocation
    error is a plain ``RuntimeError``); a torch allocation error or a
    ``MemoryError`` is the type that carries it. A CUDA fault in the
    primitive's own indexing is the primitive's, and ``None`` lets the row's
    status speak.
    """
    import torch

    from computronium.experiment.schema.record import FailureCause

    if isinstance(error, torch.OutOfMemoryError | MemoryError) or is_instrument_text(
        str(error)
    ):
        return FailureCause.INSTRUMENT.value
    return None
