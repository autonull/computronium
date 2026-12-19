"""TODO159 pass 1: blind vs legality-conditioned axis draws on a fixed budget.

Same tasks, same harvested levels, 100 draws each; every drawn axis map is
built with ``coordinate_for`` at the task's default params and checked with
the one legality source, ``refusal_for``. No result rows are spent.

Measured 2026-12-19 (100 draws per task, CPU):

- xor: blind 6 legal / 94 refused; conditional 100 legal / 0 refused.
- digits: blind 7 / 93; conditional 100 / 0.
- char_ngram: blind 6 / 94; conditional 100 / 0.
- cora: blind 2 / 98; conditional 100 / 0.
- breast_cancer: blind 6 / 94; conditional 100 / 0.

Run from the repository root::

    uv run python scripts/probes/todo159_sampler_rate.py
"""

from __future__ import annotations

import random
from collections import Counter
from typing import TYPE_CHECKING

from computronium.measure.legality import LegalityIndex
from computronium.measure.systems import (
    AXES,
    coordinate_for,
    levels_for_task,
    reference_system,
    refusal_for,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

TASKS: tuple[str, ...] = ("xor", "digits", "char_ngram", "cora", "breast_cancer")
DRAWS = 100


def measure(
    task: str, levels: Mapping[str, Sequence[str]], *, draws: int = DRAWS
) -> dict[str, object]:
    """Blind and conditional legal rates for one task."""
    reference = reference_system(task, device="cpu")
    index = LegalityIndex(task, reference, levels, device="cpu")
    blind_rng = random.Random(0)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - fixed-budget probe
    conditional_rng = random.Random(0)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - fixed-budget probe
    blind_reasons: Counter[str] = Counter()
    conditional_reasons: Counter[str] = Counter()
    blind_legal = conditional_legal = 0
    for _ in range(draws):
        blind = {axis: blind_rng.choice(levels[axis]) for axis in AXES}
        blind_refusal = refusal_for(
            coordinate_for(blind, task, device="cpu"), task, device="cpu"
        )
        if blind_refusal is None:
            blind_legal += 1
        else:
            blind_reasons[blind_refusal] += 1
        drawn, reason = index.draw(AXES, conditional_rng)
        if drawn is None:
            conditional_reasons[reason or "no declared value"] += 1
            continue
        conditional_refusal = refusal_for(
            coordinate_for(drawn, task, device="cpu"), task, device="cpu"
        )
        if conditional_refusal is None:
            conditional_legal += 1
        else:
            conditional_reasons[conditional_refusal] += 1
    return {
        "task": task,
        "draws": draws,
        "blind_legal": blind_legal,
        "conditional_legal": conditional_legal,
        "blind_reasons": blind_reasons.most_common(3),
        "conditional_reasons": conditional_reasons.most_common(3),
    }


def main() -> int:
    print("| task | draws | blind legal | conditional legal | top blind refusal |")
    print("|---|---:|---:|---:|---|")
    for task in TASKS:
        data = measure(task, levels_for_task(task))
        top = data["blind_reasons"]
        first = top[0][0] if isinstance(top, list) and top else "-"
        print(
            f"| {task} | {data['draws']} | {data['blind_legal']} "
            f"| {data['conditional_legal']} | {first} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
