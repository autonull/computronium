"""TODO136 C5/C6 probes (measured 2026-12-12, xor/digits/char_ngram cells).

C5 (geometry x shape refusals, 14 store rows): bypassing ``task_refusal``
in-process, conv on xor/char_ngram dies in training (tensor size mismatch)
and graph on xor/digits dies demanding ``edge_index`` — both refusals
confirmed. NCA and spatial_lattice train bypassed on xor and char_ngram
(nca reshapes the flat vector onto its ``(1, 1)`` grid; a spatial lattice
projects any input width onto its sites), so the rank>=3 rule was wrong
for them and now applies to conv only
(``search_space._is_geometry_task_compatible``).

C6 (settle dynamics): every settle dynamics trains on digits under a
legal pairing at a 4-batch budget (chance-level ``val_acc``, matching the
energy_minimization control at the same budget — trainability, not
quality): diffusion+recurrent+temporal_trace 12.4 s,
error_predictive_coding+feedforward+local_goodness 0.3 s,
predictive_settling+feedforward+local_goodness 21.8 s,
spike_integration+feedforward+temporal_trace 0.6 s,
pc_alm+feedforward+pc_alm 24.0 s. Their startup 0-ok rows were
wrong-pairing artifacts (TODO135 row 16).

Run: uv run python scripts/probes/todo136_refusal_settle_probes.py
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

C5_CASES = [
    ("C5 xor conv", {**BASE, "geometry": "conv"}, "xor"),
    ("C5 xor nca", {**BASE, "geometry": "nca"}, "xor"),
    ("C5 xor spatial_lattice", {**BASE, "geometry": "spatial_lattice"}, "xor"),
    ("C5 xor graph", {**BASE, "geometry": "graph"}, "xor"),
    ("C5 digits graph", {**BASE, "geometry": "graph"}, "digits"),
    ("C5 char_ngram conv", {**BASE, "geometry": "conv"}, "char_ngram"),
    ("C5 digits conv (legal control)", {**BASE, "geometry": "conv"}, "digits"),
]

C6_CASES = [
    (
        "C6 diffusion+recurrent+temporal_trace digits",
        {
            **BASE,
            "geometry": "recurrent",
            "dynamics": "diffusion",
            "credit": "temporal_trace",
        },
        "digits",
    ),
    (
        "C6 error_predictive_coding+ff+local_goodness digits",
        {**BASE, "dynamics": "error_predictive_coding", "credit": "local_goodness"},
        "digits",
    ),
    (
        "C6 predictive_settling+ff+local_goodness digits",
        {**BASE, "dynamics": "predictive_settling", "credit": "local_goodness"},
        "digits",
    ),
    (
        "C6 spike_integration+ff+temporal_trace digits",
        {**BASE, "dynamics": "spike_integration", "credit": "temporal_trace"},
        "digits",
    ),
    (
        "C6 pc_alm+ff+pc_alm digits",
        {**BASE, "dynamics": "pc_alm", "credit": "pc_alm"},
        "digits",
    ),
    (
        "C6 energy_minimization+ff+gradient digits (control)",
        {**BASE, "dynamics": "energy_minimization"},
        "digits",
    ),
]


def main() -> None:
    print("-- C5 direct (kernel refusal active) --")
    for label, axes, task in C5_CASES:
        _probe(label, axes, task)
    print("-- C5 bypass (task_refusal patched out, probe-only) --")
    original = search_space.task_refusal
    search_space.task_refusal = lambda *args, **kwargs: None  # probe-only
    try:
        for label, axes, task in C5_CASES[:-1]:
            _probe(label + " [bypass]", axes, task)
    finally:
        search_space.task_refusal = original
    print("-- C6 legal pairings, digits --")
    for label, axes, task in C6_CASES:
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
                budget_id="todo136_probe",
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
