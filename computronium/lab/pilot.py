"""The lab's cost model: a watchdog priced from a measured pilot.

The watchdog is a safety cap, not a budget: it is ``2 x`` the measured
walltime of the same cell at the same epochs. A pilot that survives its
bootstrap cap is a price; one that does not is the first defect.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from computronium.lab.pool import Pool
    from computronium.lab.space import Box

__all__ = ["Price", "load", "price", "save"]

#: The foreground bootstrap cap: one cheap cell, never a campaign.
BOOTSTRAP_S = 300.0
#: The watchdog multiple: a safety cap above the measured price.
WATCHDOG_MULTIPLE = 2.0


@dataclass(frozen=True, slots=True)
class Price:
    """One cell's measured cost: the fixed startup and the training itself.

    A rung's cost is ``startup + pilot x rung size``. The startup is the
    process, the import and the task's first setup; it is charged once per
    cell, so a watchdog priced from the cell's own walltime alone would kill
    every spawned worker before it measured anything (measured 2026-12-07:
    0.3 s watchdog against a 4 s spawn). Since TODO128 R8 a lane's pool
    worker is warmed once outside every watchdog, so a price measured on a
    warm pool reports the warm startup — the cold import is paid once per
    lane by the pool, never inside a cell's budget.
    """

    task: str
    fidelity: str
    epochs: int
    startup_s: float
    cell_s: float
    #: The box the price belongs to: a cost belongs to a cell, not a task.
    box: str = ""
    #: Whether the terms were measured. A fallback cap is a bound, not a price.
    measured: bool = True

    @property
    def walltime_s(self) -> float:
        """The cell's total cost: startup plus training."""
        return self.startup_s + self.cell_s

    def per_epoch(self) -> float:
        """The measured price of one epoch, without the startup."""
        return self.cell_s / max(1, self.epochs)

    def watchdog_for(self, epochs: int, workers: int = 1) -> float:
        """The watchdog for a run at ``epochs`` across ``workers``.

        A pilot is measured alone; a cell in a pool of ``N`` gets ``1/N`` of the
        CPU, so both the startup and the training inflate by ``N``. Charging
        the inflation is the same fact ``gpu_fraction = 1 / workers`` declares
        (measured 2026-12-07: muon's cell is 11 s solo and 45 s at three
        workers, so a 35 s solo-priced cap killed three healthy ladder points).

        A fallback cap already bounds the worker, so it is not inflated: the
        multiple applies only to a measured term (the fallback is what a cell
        gets when no measurement exists).
        """
        scale = max(1, workers) if self.measured else 1
        return WATCHDOG_MULTIPLE * self.walltime_for(epochs) * scale

    def walltime_for(self, epochs: int) -> float:
        """The cell's walltime at ``epochs``, measured alone."""
        return self.startup_s + self.per_epoch() * max(1, epochs)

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
            measured=bool(data.get("measured", True)),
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
    owned = pool is None
    cell_pool = pool or CellPool(workers=1, timeout_s=bootstrap_s)
    started = time.monotonic()
    try:
        result = cell_pool.run(spec)
    finally:
        if owned:
            cell_pool.close()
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
