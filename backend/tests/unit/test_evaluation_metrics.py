from app.evaluation.metrics import (
    METRIC_DEFINITIONS,
    labelled_status_accuracy,
    requirement_recall_precision,
    skill_recall_precision,
    status_bucket,
)


def test_metric_definitions_require_ground_truth_only_when_labelled() -> None:
    assert METRIC_DEFINITIONS["cv_skill_recall"]["requires_ground_truth"] is True
    assert METRIC_DEFINITIONS["labelled_status_accuracy"]["requires_ground_truth"] is True
    assert METRIC_DEFINITIONS["insufficient_evidence_count"]["requires_ground_truth"] is False
    assert METRIC_DEFINITIONS["unverified_potential_count"]["requires_ground_truth"] is False
    for name, definition in METRIC_DEFINITIONS.items():
        assert definition["definition"]
        if "precision" in name or "recall" in name or "accuracy" in name:
            assert definition["requires_ground_truth"] is True


def test_skill_recall_precision_uses_labelled_sets() -> None:
    metrics = skill_recall_precision(["Python", "SQL"], ["Python", "SQL", "Airflow"])
    assert metrics["cv_skill_recall"] == 0.6667
    assert metrics["cv_skill_precision"] == 1.0


def test_requirement_metrics_skip_unlabelled_incomplete_jobs() -> None:
    metrics = requirement_recall_precision(["Python"], [])
    assert metrics["requirement_recall"] is None
    assert metrics["excluded"] is True


def test_unknown_statuses_are_not_counted_as_missing() -> None:
    counts = status_bucket(
        [
            {"skill_status": "unverified_potential_match"},
            {"skill_status": "insufficient_evidence"},
            {"skill_status": "confirmed_missing"},
        ],
        "insufficient_evidence",
    )
    assert counts["unverified_potential_count"] == 1
    assert counts["insufficient_evidence_count"] == 2
    assert counts["confirmed_missing_count"] == 1


def test_labelled_accuracy_ignores_unlabelled_rows() -> None:
    result = labelled_status_accuracy(
        [
            {"expected_skill_status": "verified_match", "observed_skill_status": "verified_match"},
            {"expected_skill_status": None, "observed_skill_status": "confirmed_missing"},
        ]
    )
    assert result["labelled_probe_count"] == 1
    assert result["labelled_status_accuracy"] == 1.0
