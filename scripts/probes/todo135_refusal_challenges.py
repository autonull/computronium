"""TODO135 refusal challenges C1/C2/C4 (measured 2026-12-12, xor/digits cells).

Round 1 (direct evaluate_cell): batch-layout and token-lane rules fire inside
the kernel; causal_transformer trains on digits (declared rank-3 shape,
vision patch mode) at chance under a 4-batch budget.

Round 2 (task_refusal patched out in-process only): sequence credits still
die at compose — ``sequence_credit_requires_recurrent_geometry`` — so the
C1 refusal is confirmed by two layers. Correct C2 pairings train:
surrogate+routing on xor (0.4375), thermodynamic+energy_minimization on xor
(0.4531) and digits (0.0703, chance at this budget). The startup ``illegal``
errors were wrong-pairing cells dying at compose because task_refusal did
not consult the void constraints; task_refusal now applies them (row 16).

Run: uv run python scripts/probes/todo135_refusal_challenges.py
"""

from computronium.experiment.kernel import search_space
from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.systems import coordinate_for

BASE = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "gradient",
    "update": "euclidean",
}

CASES = [
    ("C1 eligibility_prop xor", {**BASE, "credit": "eligibility_prop"}, "xor"),
    ("C1 rtrl_reference xor", {**BASE, "credit": "rtrl_reference"}, "xor"),
    (
        "C4 causal_transformer digits",
        {**BASE, "geometry": "causal_transformer"},
        "digits",
    ),
    ("C4 causal_transformer xor", {**BASE, "geometry": "causal_transformer"}, "xor"),
    ("C2 surrogate xor", {**BASE, "credit": "surrogate"}, "xor"),
    (
        "C2 surrogate+routing xor",
        {**BASE, "credit": "surrogate", "geometry": "routing"},
        "xor",
    ),
    (
        "C2 thermo+energy xor",
        {**BASE, "credit": "thermodynamic_contrast", "dynamics": "energy_minimization"},
        "xor",
    ),
]


def main() -> None:
    print("-- direct (kernel refusal active) --")
    for label, axes, task in CASES:
        _probe(label, axes, task)
    print("-- task_refusal patched out (C1 bypass) --")
    search_space.task_refusal = lambda *args, **kwargs: None  # probe-only
    for label, axes, task in CASES[:2]:
        _probe(label, axes, task)


def _probe(label: str, axes: dict[str, str], task: str) -> None:
    try:
        coordinate = coordinate_for(axes, task, device="cpu")
        evaluation = evaluate_cell(
            coordinate,
            Schedule(
                fidelity="L0",
                seed=0,
                n_seeds=1,
                epochs=1,
                batch_limit=4,
                budget_id="challenge_probe",
                task_id=task,
                batch_size=32,
                device="cpu",
                deterministic=True,
            ),
        )
        print(f"{label}: TRAINED val_acc={evaluation.metrics.get('val_acc')}")
    except Exception as exc:  # probe: any death is the datum
        print(f"{label}: DIED {type(exc).__name__}: {str(exc)[:140]}")


if __name__ == "__main__":
    main()
