"""Lock: a recorded claim replays at its registration's box (TODO122 X8).

The first audit read the row's ``candidate.box`` (the control, the knob at its
default) and both recorded claims appeared to fail. They replay as claims from
``claim.box`` and as coordinates from ``candidate.box``: the box is the
registration's, never the row's.

The measured artifact is local (``results/`` is not committed), so the lock
also builds the same shape: a registration written with the knob pinned, as
both recorded claims were, replays a claim at its own box and a coordinate at
the control's.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from computronium.experiment.sec_claims import (
    claim_records,
    recorded_registration,
    replay_box,
    replay_claim,
)
from computronium.experiment.sec_deep_dive import claim_verdict
from computronium.validation.preregistration import PairedComparison

ROOT: Final = Path(__file__).resolve().parents[3]
CLAIMS: Final = ROOT / "results" / "sec_claims" / "claims.json"
#: The record-first artifacts: one run per claim, each cell naming its record.
RECORD_ARTIFACTS: Final = (
    CLAIMS,
    ROOT / "results" / "sec_claims" / "claims_d3.json",
    ROOT / "results" / "sec_claims" / "claims_local_contrastive.json",
)
RECORD_STORE: Final = ROOT / "experiments" / "sec_claims.duckdb"


def _pair() -> PairedComparison:
    """The artifact's local_contrastive pair: d = 6.77 clears the minimum."""
    return PairedComparison(
        n=5,
        mean_diff=0.238,
        ci_lower=0.2258,
        ci_upper=0.2821,
        p_value=0.0073,
        cohens_dz=6.766,
    )


def _record() -> dict:
    """One recorded claim as the artifact carries it: the knob pinned."""
    from computronium.experiment.sec_claims import ClaimCandidate, register_claim
    from computronium.experiment.sec_loop import base_schedule, claim_box

    candidate = ClaimCandidate(
        primitive="primitive.credit_assignment.beta",
        axis="credit",
        level="beta",
        task="mnist",
        knob="credit.feedback_scale",
        default=0.01,
        best_factor=10.0,
        best_value=0.1,
        effect=0.3,
        box={"credit": "beta", "credit.feedback_scale": 0.01},
    )
    schedule = base_schedule("mnist", "cpu")
    assert schedule is not None
    registration = register_claim(candidate, schedule)
    # The recorded shape: the registration pinned the knob it varied, which is
    # the defect A26 fixed in the builder and which the two claims carry.
    pinned = {**claim_box(candidate, schedule), candidate.knob: candidate.best_value}
    return {
        "candidate": candidate.to_dict(),
        "claim": {**registration.to_dict(), "box": pinned},
        "effect": {
            "n": 5,
            "mean_diff": 0.238,
            "ci_lower": 0.2258,
            "ci_upper": 0.2821,
            "p_value": 0.0073,
            "cohens_dz": 6.766,
        },
        "verdict": "claim",
    }


def test_a_recorded_claim_replays_from_its_registration_box() -> None:
    """A claim replays as a claim at the box its registration declared."""
    record = _record()
    assert replay_claim(record) == "claim"
    assert replay_box(record) == record["claim"]["box"]


def test_the_audit_turns_red_when_it_reads_the_candidate_box() -> None:
    """The control box is another instrument: the same pair is a coordinate.

    This is the defect X8 measured: reading ``candidate.box`` turned two
    claims into two coordinates.
    """
    record = _record()
    control = record["candidate"]["box"]
    assert control != replay_box(record)
    assert claim_verdict(_pair(), recorded_registration(record), control) == (
        "coordinate"
    )


def test_a_record_without_a_pair_is_a_coordinate() -> None:
    """A claim that cannot replay is a coordinate, not a claim (M1)."""
    record = _record()
    assert replay_claim({**record, "effect": None}) == "coordinate"


def test_a_marginal_pair_replays_its_mark() -> None:
    """A pair inside one standard error replays marginal, not a claim (X9)."""
    record = _record()
    effect = {
        **record["effect"],
        "mean_diff": 0.012,
        "ci_lower": 0.0067,
        "ci_upper": 0.0173,
        "cohens_dz": 2.0,
    }
    assert replay_claim({**record, "effect": effect}) == "marginal"


def test_a_claim_cell_carries_its_record(tmp_path: Path) -> None:
    """Every measured cell names the record the store holds (X5).

    A claim run without a sink keeps the cell's replay hash and loses its
    record: the artifact is a number that cannot be replayed. With the store
    sink, each cell names its ``record_id`` and the store holds that record.
    """
    from computronium.experiment.evidence.store import RecordStore, StoreConfig
    from computronium.experiment.execution.streams import record_sink
    from computronium.experiment.sec_claims import (
        ClaimCandidate,
        claim_fidelity,
        register_claim,
        run_claim,
    )
    from computronium.experiment.sec_loop import base_schedule, claim_box

    candidate = ClaimCandidate(
        primitive="primitive.credit_assignment.beta",
        axis="credit",
        level="beta",
        task="mnist",
        knob="credit.feedback_scale",
        default=0.01,
        best_factor=10.0,
        best_value=0.1,
        effect=0.3,
        box={"credit": "beta", "credit.feedback_scale": 0.01},
    )
    base = base_schedule("mnist", "cpu")
    assert base is not None
    schedule = claim_fidelity(base, "L2")
    registration = register_claim(candidate, schedule)
    box = claim_box(candidate, schedule)
    store_path = tmp_path / "claims.duckdb"

    def measure(coordinate, run, *, sink=None):
        value = coordinate.params[candidate.knob]
        record = _cell_record(coordinate, run)
        assert sink is not None
        sink(record)
        return {
            "status": "measured",
            "val_acc": 0.2 + (0.06 if value == candidate.best_value else 0.0),
            "loss": 1.0,
            "walltime_s": 0.1,
            "replay_hash": record.to_dict()["provenance"]["code_sha"],
            "record_id": record.record_id,
            "box": {**box, candidate.knob: value, "seed": run.seed},
        }

    with RecordStore(StoreConfig(path=store_path)) as store:
        claim = run_claim(
            candidate,
            registration,
            schedule,
            measure=measure,
            sink=record_sink(store),
        )

    assert len(claim.cells) == 2 * 5
    assert all(cell.record_id for cell in claim.cells)
    with RecordStore(StoreConfig(path=store_path)) as store:
        for cell in claim.cells:
            held = store.get_record(cell.record_id or "")
            assert held is not None
            assert held.to_dict()["provenance"]["code_sha"] == cell.replay_hash


def _cell_record(coordinate, run):
    """One cell's record, as the store sink writes it."""
    from computronium.experiment.schema import (
        DataOrigin,
        FailureCause,
        GateVerdict,
        Maturity,
        Provenance,
        Record,
        ReproducibilityClass,
        Severity,
        Status,
    )

    return Record.create(
        run_id="claims-lock",
        coordinate=coordinate,
        schedule=run,
        provenance=Provenance(
            env={"lock": "claims"},
            dataset="mnist",
            dataset_version="1.0",
            code_sha="claims-lock",
            policy="claims-lock",
            links={"run_id": "claims-lock"},
            data_origin=DataOrigin.EXPLORATION,
        ),
        status=Status(
            gate_verdict=GateVerdict.PENDING,
            defect="",
            cause=FailureCause.UNKNOWN,
            severity=Severity.LOW,
            quarantine=False,
            maturity=Maturity.L0,
            uncertainty={},
            reproducibility=ReproducibilityClass.REPLAYABLE,
            assessment_procedure_version="claims-lock",
            ceec_link=None,
        ),
        payload={"val_acc": 0.2},
    )


def test_a_claim_stamps_its_gate_on_its_records(tmp_path: Path) -> None:
    """A claim's cells carry PASS, not the screen's PENDING (X13).

    The export reads the achieved seeds (X12), and the gate must pass: a
    claim writes PASS on its records, and the export then sees the claim.
    Falsifiable: without the stamp the store's status is PENDING and the
    export refuses the claim.
    """
    from computronium.experiment.evidence.ceec_export import export_claims_to_ceec
    from computronium.experiment.evidence.store import RecordStore, StoreConfig
    from computronium.experiment.execution.streams import record_sink
    from computronium.experiment.sec_claims import (
        ClaimCandidate,
        claim_fidelity,
        register_claim,
        run_claim,
    )
    from computronium.experiment.sec_loop import base_schedule, claim_box

    candidate = ClaimCandidate(
        primitive="primitive.credit_assignment.beta",
        axis="credit",
        level="beta",
        task="mnist",
        knob="credit.feedback_scale",
        default=0.01,
        best_factor=10.0,
        best_value=0.1,
        effect=0.3,
        box={"credit": "beta", "credit.feedback_scale": 0.01},
    )
    base = base_schedule("mnist", "cpu")
    assert base is not None
    schedule = claim_fidelity(base, "L2")
    registration = register_claim(candidate, schedule)
    box = claim_box(candidate, schedule)
    store_path = tmp_path / "claims.duckdb"

    def measure(coordinate, run, *, sink=None):
        value = coordinate.params[candidate.knob]
        record = _cell_record(coordinate, run)
        assert sink is not None
        sink(record)
        return {
            "status": "measured",
            "val_acc": 0.2 + (0.06 if value == candidate.best_value else 0.0),
            "loss": 1.0,
            "walltime_s": 0.1,
            "replay_hash": record.to_dict()["provenance"]["code_sha"],
            "record_id": record.record_id,
            "box": {**box, candidate.knob: value, "seed": run.seed},
        }

    with RecordStore(StoreConfig(path=store_path)) as store:
        claim = run_claim(
            candidate,
            registration,
            schedule,
            measure=measure,
            sink=record_sink(store),
        )
        records = list(store.query_records())
        link = export_claims_to_ceec(
            store,
            "claims-lock",
            ceec_ledger_path=tmp_path / "ceec.sqlite3",
            ceec_artifacts_dir=tmp_path / "ceec_artifacts",
        )

    assert claim.verdict == "claim"
    assert records
    assert all(record.status.gate_verdict.value == "PASS" for record in records)
    assert link is not None


def test_the_registration_class_is_read_from_its_keys() -> None:
    """One record carries ``min_d`` or ``threshold``: the key is the class."""
    record = _record()
    registration = recorded_registration(record)
    assert registration.to_dict() == record["claim"]
    assert ("min_d" in record["claim"]) is hasattr(registration, "min_d")


def test_the_artifact_replays_its_recorded_claims() -> None:
    """Every recorded claim replays the verdict it recorded."""
    if not CLAIMS.exists():
        pytest.skip(f"no local claims artifact at {CLAIMS}")
    records = [record for record in claim_records(CLAIMS) if record.get("effect")]
    assert records
    assert [replay_claim(record) for record in records] == [
        record["verdict"] for record in records
    ]


@pytest.mark.parametrize("artifact", RECORD_ARTIFACTS, ids=lambda path: path.stem)
def test_the_record_artifact_carries_every_cell_record(artifact: Path) -> None:
    """The record-first claim's cells name the records the store holds (X5)."""
    if not (artifact.exists() and RECORD_STORE.exists()):
        pytest.skip(f"no local record-first claim artifact at {artifact}")
    from computronium.experiment.evidence.store import RecordStore, StoreConfig

    cells = [
        cell
        for claim in json.loads(artifact.read_text(encoding="utf-8"))["claims"]
        for cell in claim["cells"]
    ]
    assert cells
    with RecordStore(StoreConfig(path=RECORD_STORE)) as store:
        for cell in cells:
            held = store.get_record(cell["record_id"])
            assert held is not None
            assert held.to_dict()["provenance"]["code_sha"] == cell["replay_hash"]
