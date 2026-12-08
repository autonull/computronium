"""Record specification for experiment results."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Any

from computronium.experiment.schema.coordinate import (
    Coordinate,
    Provenance,
    Schedule,
)


def _canonical_json(obj: Any) -> str:
    """Serialize to canonical JSON for hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class GateVerdict(StrEnum):
    """Gate verdict for experiment status."""

    PASS_ = "PASS"  # ruff: ignore[hardcoded-password-string]
    FAIL = "FAIL"
    QUARANTINE = "QUARANTINE"
    PENDING = "PENDING"


class FailureCause(StrEnum):
    """Failure cause taxonomy."""

    UNKNOWN = "unknown"
    NUMERICAL = "numerical"
    TIMEOUT = "timeout"
    OOM = "oom"
    INVALID_CONFIG = "invalid_config"
    #: The ontology refuses the box as declared: a forbidden pairing, or a
    #: topology whose parameters the cell does not supply. Not the primitive.
    ILLEGAL = "illegal"
    RUNTIME_ERROR = "runtime_error"
    CONSTRAINT_VIOLATION = "constraint_violation"
    DIVERGENCE = "divergence"
    #: The machine failed, not the primitive: a device allocation that cannot
    #: fit, a driver that cannot initialise, an out-of-memory kill, or a worker
    #: lost under shared load. Measured 2026-12-08: 37 of 43 `error` rows in
    #: the 3-task matrix were CUBLAS allocation failures at three workers
    #: (TODO128 R0).
    INSTRUMENT = "instrument"


class Severity(StrEnum):
    """Severity levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Maturity(StrEnum):
    """Maturity levels for experiment records."""

    L0 = "l0"  # Initial mapping
    L1 = "l1"  # Verified
    L2 = "l2"  # Claim-grade


class ReproducibilityClass(StrEnum):
    """Reproducibility classification per WP1.5 scientific validity protocol.

    Three distinct classes:
    - REPLAYABLE: Same code + seed + schedule → same execution request
    - COMPUTATIONALLY_REPRODUCIBLE: Same env reproduces numerics within tolerance
    - SCIENTIFICALLY_REPRODUCIBLE: Independent experiment reproduces reported effect
    """

    REPLAYABLE = "replayable"
    COMPUTATIONALLY_REPRODUCIBLE = "computationally_reproducible"
    SCIENTIFICALLY_REPRODUCIBLE = "scientifically_reproducible"


@dataclass(frozen=True, slots=True)
class Status:
    """Primary status fields for an experiment record.

    Three-tier status model (per WP5 feedback):
    - Observations: loss, accuracy, runtime, seed, variance, failure_signal, hardware, dataset
    - Assessments: gate_verdict, quarantine, maturity, failure_classification (produced by
      a named, versioned procedure; assessment_procedure_version in status)
    - Derived Claims: claim_eligible, promoted, beats_baseline, robust, generalizes
      (pure queries, never stored)
    """

    gate_verdict: GateVerdict
    defect: str
    cause: FailureCause
    severity: Severity
    quarantine: bool
    maturity: Maturity
    uncertainty: dict[str, Any]
    reproducibility: ReproducibilityClass
    assessment_procedure_version: str
    ceec_link: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.gate_verdict, GateVerdict):
            raise TypeError(
                f"gate_verdict must be GateVerdict, got {type(self.gate_verdict)}"
            )
        if not isinstance(self.cause, FailureCause):
            raise TypeError(f"cause must be FailureCause, got {type(self.cause)}")
        if not isinstance(self.severity, Severity):
            raise TypeError(f"severity must be Severity, got {type(self.severity)}")
        if not isinstance(self.maturity, Maturity):
            raise TypeError(f"maturity must be Maturity, got {type(self.maturity)}")
        if not isinstance(self.reproducibility, ReproducibilityClass):
            raise TypeError(
                f"reproducibility must be ReproducibilityClass, got {type(self.reproducibility)}"
            )


@dataclass(frozen=True, slots=True)
class Record:
    """Complete experiment record."""

    record_id: str
    seq: int
    run_id: str
    schema_version: int
    cell_key: str
    measurement_key: str
    substrate: str
    geometry: str
    dynamics: str
    plasticity: str
    credit: str
    update: str
    params: dict[str, Any]
    # The values the cell actually trained at, when composition resolved more
    # than the declaration carried. Kept beside `params`, never merged into it:
    # `params` is the record's identity, and a record whose identity cannot be
    # recomputed from itself is not identified.
    effective_params: dict[str, Any]
    schedule: Schedule
    provenance: Provenance
    status: Status
    payload: dict[str, Any]
    unknown: dict[str, Any] | None

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if (
                field.name in {"params", "effective_params", "payload", "unknown"}
                and value is not None
                and not isinstance(value, dict)
            ):
                raise TypeError(f"Record.{field.name} must be dict or None")
            if field.name == "schedule" and not isinstance(value, Schedule):
                raise TypeError("Record.schedule must be Schedule")
            if field.name == "provenance" and not isinstance(value, Provenance):
                raise TypeError("Record.provenance must be Provenance")
            if field.name == "status" and not isinstance(value, Status):
                raise TypeError("Record.status must be Status")

    @classmethod
    def create(
        cls,
        run_id: str,
        coordinate: Coordinate,
        schedule: Schedule,
        provenance: Provenance,
        status: Status,
        payload: dict[str, Any],
        unknown: dict[str, Any] | None = None,
        schema_version: int | None = None,
        effective_params: dict[str, Any] | None = None,
    ) -> Record:
        from computronium.experiment.schema.versioning import current_schema_version

        schema_version = (
            current_schema_version() if schema_version is None else schema_version
        )
        """Create a new record with computed identity keys."""
        cell_key = coordinate.cell_key()
        measurement_key = coordinate.measurement_key(schedule)
        record_id = hashlib.sha256(
            _canonical_json({
                "run_id": run_id,
                "cell_key": cell_key,
                "measurement_key": measurement_key,
            }).encode()
        ).hexdigest()

        return cls(
            record_id=record_id,
            seq=0,  # Assigned by store on append
            run_id=run_id,
            schema_version=schema_version,
            cell_key=cell_key,
            measurement_key=measurement_key,
            substrate=coordinate.substrate,
            geometry=coordinate.geometry,
            dynamics=coordinate.dynamics,
            plasticity=coordinate.plasticity,
            credit=coordinate.credit,
            update=coordinate.update,
            params=dict(coordinate.params),
            effective_params=(
                dict(effective_params)
                if effective_params is not None
                else dict(coordinate.params)
            ),
            schedule=schedule,
            provenance=provenance,
            status=status,
            payload=payload,
            unknown=unknown,
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "record_id": self.record_id,
            "seq": self.seq,
            "run_id": self.run_id,
            "schema_version": self.schema_version,
            "cell_key": self.cell_key,
            "measurement_key": self.measurement_key,
            "substrate": self.substrate,
            "geometry": self.geometry,
            "dynamics": self.dynamics,
            "plasticity": self.plasticity,
            "credit": self.credit,
            "update": self.update,
            "params": self.params,
            "effective_params": self.effective_params,
            "schedule": self.schedule.to_dict(),
            "provenance": self.provenance.to_dict(),
            "status": {
                "gate_verdict": self.status.gate_verdict.value,
                "defect": self.status.defect,
                "cause": self.status.cause.value,
                "severity": self.status.severity.value,
                "quarantine": self.status.quarantine,
                "maturity": self.status.maturity.value,
                "uncertainty": self.status.uncertainty,
                "reproducibility": self.status.reproducibility.value,
                "assessment_procedure_version": self.status.assessment_procedure_version,
                "ceec_link": self.status.ceec_link,
            },
            "payload": self.payload,
            "unknown": self.unknown,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Record:
        """Create Record from dictionary (as read from store)."""
        return cls(
            record_id=data["record_id"],
            seq=data["seq"],
            run_id=data["run_id"],
            schema_version=data["schema_version"],
            cell_key=data["cell_key"],
            measurement_key=data["measurement_key"],
            substrate=data["substrate"],
            geometry=data["geometry"],
            dynamics=data["dynamics"],
            plasticity=data["plasticity"],
            credit=data["credit"],
            update=data["update"],
            params=data["params"],
            effective_params=data.get("effective_params", data["params"]),
            schedule=Schedule.from_dict(data["schedule"]),
            provenance=Provenance.from_dict(data["provenance"]),
            status=Status(
                gate_verdict=GateVerdict(data["status"]["gate_verdict"]),
                defect=data["status"]["defect"],
                cause=FailureCause(data["status"]["cause"]),
                severity=Severity(data["status"]["severity"]),
                quarantine=data["status"]["quarantine"],
                maturity=Maturity(data["status"]["maturity"]),
                uncertainty=data["status"]["uncertainty"],
                reproducibility=ReproducibilityClass(data["status"]["reproducibility"]),
                assessment_procedure_version=data["status"][
                    "assessment_procedure_version"
                ],
                ceec_link=data["status"]["ceec_link"],
            ),
            payload=data["payload"],
            unknown=data.get("unknown"),
        )


__all__ = [
    "FailureCause",
    "GateVerdict",
    "Maturity",
    "Record",
    "ReproducibilityClass",
    "Severity",
    "Status",
    "_canonical_json",
]
