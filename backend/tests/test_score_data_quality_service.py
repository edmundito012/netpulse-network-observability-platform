"""A current score requires coherent, recent, measured inputs."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.services.score_data_quality_service import evaluate_score_window

NOW = datetime(2026, 12, 13, 18, 0, tzinfo=UTC)


def sample(index, age, **changes):
    values = {
        "id": index,
        "device_id": 3,
        "checked_at": NOW - timedelta(seconds=age),
        "status": "ONLINE",
        "response_time_ms": 10.0,
        "jitter_ms": 2.0,
        "packet_loss_percent": 0.0,
    }
    values.update(changes)
    return SimpleNamespace(**values)


def evaluate(samples):
    return evaluate_score_window(samples, device_id=3, now=NOW, interval_seconds=30)


def test_recent_complete_series_is_available_and_ordered():
    result = evaluate([sample(3, 10), sample(1, 70), sample(2, 40)])

    assert result.available
    assert [item.id for item in result.complete_samples] == [1, 2, 3]
    assert result.metadata["complete_samples"] == 3
    assert result.metadata["device_id"] == 3


@pytest.mark.parametrize(
    ("samples", "status"),
    [
        ([], "NO_DATA"),
        ([sample(1, 91)], "STALE"),
        ([sample(1, -1)], "FUTURE_TIMESTAMP"),
        ([sample(1, 10)], "INSUFFICIENT_SAMPLES"),
        ([sample(1, 10, jitter_ms=None)], "INCOMPLETE"),
        ([sample(1, 10, status="OFFLINE")], "INCOMPLETE"),
    ],
)
def test_unusable_series_has_explicit_reason(samples, status):
    result = evaluate(samples)

    assert not result.available
    assert result.metadata["status"] == status


def test_latest_missing_value_cannot_be_hidden_by_older_samples():
    result = evaluate(
        [
            sample(1, 80),
            sample(2, 60),
            sample(3, 40),
            sample(4, 10, response_time_ms=None),
        ]
    )

    assert result.metadata["status"] == "INCOMPLETE"
    assert result.metadata["missing_measurements"]["response_time_ms"] == 1


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True, "10"])
def test_invalid_measurements_are_not_accepted(value):
    result = evaluate([sample(1, 10, jitter_ms=value)])

    assert result.metadata["status"] == "INCOMPLETE"
    assert result.metadata["invalid_measurements"]["jitter_ms"] == 1


def test_zero_measurements_are_valid():
    result = evaluate(
        [
            sample(index, age, response_time_ms=0, jitter_ms=0)
            for index, age in enumerate((70, 40, 10), start=1)
        ]
    )

    assert result.available


def test_old_samples_do_not_satisfy_minimum():
    result = evaluate([sample(1, 400), sample(2, 350), sample(3, 10)])

    assert result.metadata["samples_in_window"] == 1
    assert result.metadata["status"] == "INSUFFICIENT_SAMPLES"


def test_devices_cannot_be_mixed():
    with pytest.raises(ValueError, match="one device"):
        evaluate([sample(1, 10, device_id=4)])


def test_naive_database_timestamps_are_interpreted_as_utc():
    timestamp = (NOW - timedelta(seconds=10)).replace(tzinfo=None)
    result = evaluate([sample(1, 10, checked_at=timestamp)])

    assert result.metadata["age_seconds"] == 10
    assert result.metadata["latest_sample_at"].tzinfo == UTC
