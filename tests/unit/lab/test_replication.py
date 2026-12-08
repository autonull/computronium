"""G2 — a claim records whether it replicated, or it is one task's coordinate."""

from __future__ import annotations

from computronium.lab.registration import Registration, gate


def _registration(replicate: str | None) -> Registration:
    return Registration(
        claim="geometry=attention x substrate=analog",
        task="digits",
        kind="mechanism",
        metric="val_acc",
        direction="maximize",
        margin=0.01,
        n_max=5,
        alpha=0.05,
        reference={"geometry": "feedforward"},
        treatment={"geometry": "attention", "substrate": "analog"},
        replicate=replicate,
    )


def test_a_claim_names_whether_it_replicated() -> None:
    registration = _registration("copy_task")

    assert gate(registration, "digits") == "single-task"
    assert gate(registration, "copy_task") == "replicated"


def test_a_registration_without_a_replicate_cannot_replicate() -> None:
    assert gate(_registration(None), "digits") == "single-task"
