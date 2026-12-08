"""The lab's cost model: a watchdog priced from a measured pilot.

The watchdog is a safety cap, not a budget: it is ``2 x`` the measured
walltime of the same cell at the same epochs. A pilot that survives its
bootstrap cap is a price; one that does not is the first defect.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from computronium.lab.pool import Pool
    from computronium.lab.space import Box

__all__ = ["Price", "load", "price", "save"]

#: The foreground bootstrap cap: one cheap cell, never a campaign.
BOOTSTRAP_S = 300.0
#: The watchdog multiple: a safety cap above the measured price.
WATCHDOG_MULTIPLE = 2.0
DEFAULT_PATH = Path("results/lab/pilot.json")


@dataclass(frozen=True, slots=True)
class Price:
    """One cell's measured cost: the fixed startup and the training itself.

    A rung's cost is ``startup + pilot x rung size``. The startup is the
    process, the import and the task's first setup; it is charged once per
    cell, so a watchdog priced from the cell's own walltime alone would kill
    every spawned worker before it measured anything (measured 2026-12-07:
    0.3 s watchdog against a 4 s spawn).
    """

    task: str
    fidelity: str
    epochs: int
    startup_s: float
    cell_s: float
    #: The box the price belongs to: a cost belongs to a cell, not a task.
    box: str = ""

    @property
    def walltime_s(self) -> float:
        """The cell's total cost: startup plus training."""
        return self.startup_s + self.cell_s

    def per_epoch(self) -> float:
        """The measured price of one epoch, without the startup."""
        return self.cell_s / max(1, self.epochs)

    def watchdog_for(self, epochs: int) -> float:
        """The watchdog for a run at ``epochs``: 2x its whole measured cost.

        The startup is doubled with the training: a concurrent pool pays it
        per worker, and a cap that charges it once kills a spawned worker
        before it measures anything.
        """
        return WATCHDOG_MULTIPLE * (self.startup_s + self.per_epoch() * max(1, epochs))

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Price:
        return cls(
            task=str(data["task"]),
            fidelity=str(data["fidelity"]),
            epochs=int(data["epochs"]),  # type: ignore[arg-type]
            startup_s=float(data["startup_s"]),  # type: ignore[arg-type]
            cell_s=float(data["cell_s"]),  # type: ignore[arg-type]
            box=str(data.get("box", "")),
        )


def price(  # ruff: ignore[too-many-arguments] - the cell's own declaration
    task: str,
    box: Box,
    *,
    epochs: int = 1,
    fidelity: str = "L0",
    device: str = "auto",
    threads: int = 1,
    batch_limit: int = 0,
    param_budget: int = 50_000,
    bootstrap_s: float = BOOTSTRAP_S,
    pool: Pool | None = None,
) -> Price:
    """Measure one cell and return the price its watchdog is derived from.

    Raises:
        ValueError: The pilot did not complete; it is the first defect, not a
            price.
    """
    from computronium.lab.cell import CellSpec
    from computronium.lab.pool import Pool as CellPool

    spec = CellSpec(
        box=box,
        task=task,
        seed=0,
        epochs=epochs,
        fidelity=fidelity,
        batch_limit=batch_limit,
        param_budget=param_budget,
        device=device,
        threads=threads,
        timeout_s=bootstrap_s,
    )
    started = time.monotonic()
    result = (pool or CellPool(workers=1, timeout_s=bootstrap_s)).run(spec)
    total = time.monotonic() - started
    if result.status != "ok":
        msg = f"pilot {task}: {result.status}: {result.error}"
        raise ValueError(msg)
    cell = max(result.walltime_s, 0.01)
    return Price(
        task=task,
        fidelity=fidelity,
        epochs=epochs,
        startup_s=max(total - cell, 0.05),
        cell_s=cell,
        box=box.key(),
    )


def save(path: Path, prices: list[Price]) -> None:
    """Write the prices beside the store."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([item.to_dict() for item in prices], indent=2, sort_keys=True),
        encoding="utf-8",
    )


def load(path: Path) -> dict[tuple[str, str, int, str], Price]:
    """Read the prices, keyed by task, fidelity, epochs and the priced box.

    The epoch count is part of the key: a price measured at the screening
    budget does not answer for a run at the task's learning floor. The box is
    part of it for the same reason: a geometry that costs 21 s/epoch cannot
    inherit the reference's 4 s/epoch watchdog (measured 2026-12-07 on digits).
    """
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    items = [Price.from_dict(row) for row in data]
    return {(item.task, item.fidelity, item.epochs, item.box): item for item in items}
