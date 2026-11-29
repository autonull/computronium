"""Stub for triton package."""

from typing import Any, Literal

def jit(fn: Any) -> Any: ...
def compile(fn: Any) -> Any: ...
def language() -> Any: ...

class Autotuner: ...
class Config: ...

# Type aliases
type Tensor = Any
type Pointer = Any
type Device = Any
type Stream = Any

# Common constants
GPU: Literal["cuda"] = "cuda"
CPU: Literal["cpu"] = "cpu"

__all__ = [
    "CPU",
    "GPU",
    "Autotuner",
    "Config",
    "Device",
    "Pointer",
    "Stream",
    "Tensor",
    "compile",
    "jit",
    "language",
]
