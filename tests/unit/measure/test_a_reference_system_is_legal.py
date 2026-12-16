"""Every task's reference system is legal (TODO148 digital exercise).

The starting reference moves one axis from the base box. A time-major task
refuses the feedforward base under every credit that reads one row, and needs
the sequence credit beside the recurrent geometry: the two-axis repair finds
it, so the task enters the coverage catalogue instead of disappearing behind
an illegal reference.
"""

from __future__ import annotations

from computronium.experiment.registry.task_registry import get_task_registry
from computronium.measure.systems import reference_system, refusal_for


def test_every_task_has_a_legal_reference_system() -> None:
    illegal = [
        task
        for task in get_task_registry().task_ids()
        if refusal_for(reference_system(task, device="cpu"), task, device="cpu")
        is not None
    ]
    assert illegal == []


def test_the_time_major_task_repairs_geometry_and_credit() -> None:
    reference = reference_system("delayed_cue", device="cpu")
    assert reference.substrate == "digital"
    assert reference.geometry == "recurrent"
    assert reference.credit == "eligibility_prop"
