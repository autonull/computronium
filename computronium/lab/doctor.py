"""The doctor: can this environment produce auditable rows, before any spend?

One question, answered without measuring a cell: is the committed baseline
present and not older than the instrument classification, is the matrix on
disk the matrix the store holds, is every stored box priced (measured, never
a silent fallback), do the named artifacts belong to the store, is the
store's reference readable, does the requested device exist, and does the
lab's own source stay inside the core it may import? Each failure is a named
refusal; no refusal, READY (TODO128 R1/R4).
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.config import LabConfig

__all__ = ["CORE_TOPS", "check", "source_refusals"]

#: The only ``computronium`` top-level packages the lab may import: the
#: experiment path's closure (lab, kernel under experiment, ontology, and
#: the core/validation modules census measured in the lab's imports, plus
#: primitives, which only the doctor-time capability freeze reads — never
#: the cell path).
#: Anything else — ``algorithms``, ``acceleration``, a family package — is
#: outside the core and no ``comp`` command may pull it in (TODO128 R1).
CORE_TOPS = frozenset({
    "core",
    "experiment",
    "lab",
    "ontology",
    "primitives",
    "validation",
})

_RESULTS_LITERAL = re.compile(r"""Path\(\s*["']results/""")


def _cuda_available() -> bool:
    import torch

    return torch.cuda.is_available()


def _baseline_refusal(path: Path) -> str | None:
    from computronium.lab.health import read
    from computronium.lab.instrument import INSTRUMENT_TOKENS

    if not path.exists():
        return (
            f"baseline: no baseline at {path}; run `comp health --write-baseline` first"
        )
    try:
        rows = read(path)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return f"baseline: {path} is unreadable ({exc}); rewrite it with `comp health --write-baseline`"
    contaminated = [
        row
        for row in rows
        if row.kind == "error"
        and row.error is not None
        and any(token in row.error for token in INSTRUMENT_TOKENS)
    ]
    if contaminated:
        return (
            f"baseline: {path} predates the instrument classification: "
            f"{len(contaminated)} error row(s) carry a device failure; "
            "re-read the store and rewrite the baseline"
        )
    return None


def _matrix_refusal(health_file: Path, results: Sequence[CellResult]) -> str | None:
    if not health_file.exists():
        return None
    from computronium.lab.health import matrix, read

    try:
        on_disk = read(health_file)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return f"matrix: {health_file} is unreadable ({exc})"
    held = sorted((row.to_dict() for row in matrix(results)), key=str)
    written = sorted((row.to_dict() for row in on_disk), key=str)
    if held != written:
        return (
            f"matrix: {health_file} is stale: {len(on_disk)} row(s) on disk against "
            f"the store's {len(held)}; run `comp sweep` to rewrite it from the store"
        )
    return None


def _pilot_refusal(config: LabConfig, results: Sequence[CellResult]) -> str | None:
    from computronium.lab.pilot import load

    path = config.pilot_path
    if not path.exists():
        return None
    prices = load(path)
    fallbacks = [price for price in prices.values() if not price.measured]
    if fallbacks:
        first = fallbacks[0]
        return (
            f"pilot: {path} carries {len(fallbacks)} fallback price(s) (first: "
            f"{first.task} box {first.box}); a fallback is a bound, not a price — "
            "run `comp pilot` to measure it"
        )
    needed = {
        (
            result.spec.task,
            result.spec.fidelity,
            result.spec.epochs,
            result.spec.box.key(),
        )
        for result in results
    }
    unpriced = sorted(needed - set(prices))
    if unpriced:
        task, fidelity, epochs, box = unpriced[0]
        return (
            f"pilot: box {box} on {task} ({fidelity}, {epochs} epochs) is stored "
            f"but unpriced in {path}; run `comp pilot` before spending on it"
        )
    return None


def _foreign_refusal(config: LabConfig) -> str | None:
    for label, named in (("report", config.report), ("pilot", config.pilot)):
        if (
            named is not None
            and named.parent.resolve() != config.store.parent.resolve()
        ):
            return (
                f"{label}: {named} is not beside the store {config.store.parent} "
                "(a foreign artifact path); drop the flag so the artifact "
                "derives from the store that owns it"
            )
    return None


def _reference_refusal(config: LabConfig) -> str | None:
    from computronium.lab.cli import _reference_file
    from computronium.lab.space import Box

    path = _reference_file(config)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for box in data.values():
            Box.from_dict(box)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return f"reference: {path} is unreadable ({exc}); the store's control cannot be read"
    return None


def _freeze_refusal() -> str | None:
    from computronium.lab import capability

    path = capability.FREEZE_PATH
    if not path.exists():
        return (
            f"freeze: no capability freeze at {path}; generate it with "
            "`uv run python scripts/simplify/capability.py`"
        )
    try:
        current = path.read_text(encoding="utf-8")
        expected = capability.canonical(capability.build())
    except Exception as exc:  # ruff: ignore[blind-except] - a doctor names the failure, never tracebacks
        return f"freeze: cannot rebuild the freeze from the tree ({type(exc).__name__}: {exc})"
    if current != expected:
        return (
            f"freeze: {path} differs from the tree's declared capability; "
            "regenerate with `uv run python scripts/simplify/capability.py` "
            "and name the change, or revert the regression"
        )
    return None


def _device_refusal(config: LabConfig) -> str | None:
    if config.device == "cuda" and not _cuda_available():
        return (
            "device: cuda was requested but no CUDA device is available; "
            "the lane's memory cannot fit here — name a device that exists"
        )
    return None


def source_refusals(root: Path) -> list[str]:
    """The source boundary: no global results path, no import outside the core.

    ``config.py`` is the one home a ``results/...`` default may live in (the
    store's own default); every other module derives its artifacts from the
    store. Imports are read with ``ast`` — lazily imported names count, so a
    deferred import cannot smuggle a family package onto the path.
    """
    refusals: list[str] = []
    for path in sorted(root.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if path.name != "config.py":
            for match in _RESULTS_LITERAL.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                refusals.append(
                    f"source: {path.name}:{line} hardcodes a results/ path; "
                    "artifacts derive from the store (config.py owns the default)"
                )
        tree = ast.parse(text)
        for node in ast.walk(tree):
            found: list[tuple[int, str]] = []
            if isinstance(node, ast.Import):
                found = [(node.lineno, alias.name) for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found = [(node.lineno, node.module)]
            for lineno, name in found:
                parts = name.split(".")
                if (
                    len(parts) > 1
                    and parts[0] == "computronium"
                    and parts[1] not in CORE_TOPS
                ):
                    refusals.append(
                        f"source: {path.name}:{lineno} imports {name}, outside "
                        f"the {sorted(CORE_TOPS)} core the lab may pull"
                    )
    return refusals


def check(config: LabConfig, baseline: Path) -> list[str]:
    """Every named refusal for this run's declaration; empty means READY.

    A missing store is not a refusal: nothing is stored, so nothing can be
    stale or unpriced — a fresh clone reads READY and the first spend prices
    its own boxes. The doctor never constructs the store (that would create
    it) and never measures a cell.
    """
    from computronium.lab.store import Store

    results: list[CellResult] = (
        Store(config.store).results() if config.store.exists() else []
    )
    refusals = [
        _baseline_refusal(baseline),
        # The matrix file is the store's (cli._health_file): beside the store.
        _matrix_refusal(config.store.with_name("health.json"), results),
        _pilot_refusal(config, results),
        _foreign_refusal(config),
        _reference_refusal(config),
        _device_refusal(config),
        _freeze_refusal(),
    ]
    refusals += source_refusals(Path(__file__).parent)
    return [refusal for refusal in refusals if refusal is not None]
