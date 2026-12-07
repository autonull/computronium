import pytest

from ceec import calibration, models


@pytest.fixture
def predicted_experiment(store, scope, link_belief):
    belief_id = link_belief(_evidence(store, scope), "B-H1")
    store.create_goal("credit viability", "science", id_="G-1", belief_refs=[belief_id])
    store.revise_goal("G-1", {"science": 1.0}, scalar_utility=1.0)
    experiment = models.Experiment(
        id="X-PRED",
        question="does it work?",
        rationale="test",
        scope=scope,
        target_beliefs=[belief_id],
        target_goals=["G-1"],
        design={"seed_plan": "3", "evaluation_policy": "e", "evidence_kind": "vector"},
        prediction="improvement",
        prediction_probability=models.Probability(
            low=0.3, high=0.7, point=0.5, method="mid"
        ),
        controls=["c"],
        metrics=["m"],
        budget="quick",
        falsification_criterion="no improvement",
        overturn_criterion="rescue > 0.10",
        hard_gates=["coordinate_valid"],
        created_at="2026-01-01",
    )
    store.pre_register_experiment(experiment)
    return belief_id


def _evidence(store, scope):
    artifact = store.ingest_artifact(b"ev", "result")
    return store.record_evidence(
        "vector",
        scope,
        artifact_refs=[artifact.id],
        axes=["seed"],
        values_ref=artifact.uri,
    )


class TestCalibration:
    def test_outcome_recorded_with_scores(self, store, predicted_experiment):
        store.set_experiment_status("X-PRED", "completed")
        record = calibration.record_experiment_outcome(
            store, "X-PRED", "improved", True
        )
        assert record is not None
        assert record.brier_score == pytest.approx(0.25)
        assert record.log_score == pytest.approx(-0.6931, abs=1e-3)

    def test_no_probability_no_record(self, store, predicted_experiment):
        experiment = store.get_experiment("X-PRED")
        bare = experiment.model_copy(
            update={
                "prediction_probability": None,
                "id": "X-BARE",
                "status": "draft",
            }
        )
        store.pre_register_experiment(bare)
        store.set_experiment_status("X-BARE", "completed")
        assert (
            calibration.record_experiment_outcome(store, "X-BARE", "done", True) is None
        )

    def test_report_rates(self, store, predicted_experiment):
        gate = store.record_gate_outcome(
            "probability_threshold", "passed", "ok", belief_id=predicted_experiment
        )
        store.change_status(
            predicted_experiment, "promoted", "strong", gate_refs=[gate.id]
        )
        store.change_status(predicted_experiment, "open", "reversal")
        store.set_experiment_status("X-PRED", "completed")
        calibration.record_experiment_outcome(store, "X-PRED", "improved", True)
        report = calibration.calibration_report(store)
        assert report["calibration_records"] == 1
        assert report["promotions"] == 1
        assert report["promotion_reversal_rate"] == 1.0
        assert report["observed_success_rate"] == 1.0

    def test_review_flags(self, store, predicted_experiment):
        gate = store.record_gate_outcome(
            "probability_threshold", "passed", "ok", belief_id=predicted_experiment
        )
        store.change_status(
            predicted_experiment, "promoted", "strong", gate_refs=[gate.id]
        )
        store.change_status(predicted_experiment, "open", "reversal")
        report = calibration.calibration_report(store)
        flags = calibration.review_flags(report)
        assert "promotion_reversal_rate_high" in flags

    def test_an_interval_prediction_is_read_as_an_interval(
        self, store, predicted_experiment
    ):
        """TODO124 R7: no point, no Brier; the outcome is read as an interval."""
        interval_experiment = store.get_experiment("X-PRED").model_copy(
            update={
                "id": "X-INT",
                "status": "draft",
                "prediction_probability": models.Probability(
                    low=0.5, high=0.9, method="interval"
                ),
            }
        )
        store.pre_register_experiment(interval_experiment)
        store.set_experiment_status("X-INT", "completed")
        record = calibration.record_experiment_outcome(store, "X-INT", "improved", True)
        assert record is not None
        assert record.brier_score is None
        report = calibration.calibration_report(store)
        assert report["scored_records"] == 0
        assert report["mean_brier"] is None
        assert report["interval_records"] == 1
        assert report["interval_supported"] == 1
        assert report["interval_coverage"] == 1.0


def test_interval_predictions_are_read_as_intervals(store, predicted_experiment):
    """TODO124 R7: an interval has no point, so Brier is null; the report
    reads its outcomes as interval outcomes, not as a missing score."""
    experiment = store.get_experiment("X-PRED")
    interval = experiment.model_copy(
        update={
            "prediction_probability": models.Probability(
                low=0.4, high=0.8, method="interval"
            ),
            "id": "X-INT",
            "status": "draft",
        }
    )
    store.pre_register_experiment(interval)
    store.set_experiment_status("X-INT", "completed")
    calibration.record_experiment_outcome(store, "X-INT", "improved", True)

    report = calibration.calibration_report(store)

    assert report["mean_brier"] is None
    assert report["interval_records"] == 1
    assert report["interval_supported"] == 1
    assert report["interval_coverage"] == 1.0
