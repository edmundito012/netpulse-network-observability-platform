"""Measured inputs must replace fixed and missing-value fallback scores."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.services.measured_score_service import calculate_measured_score
from app.services.score_data_quality_service import evaluate_score_window

NOW = datetime(2026, 12, 13, 18, 0, tzinfo=UTC)


def window(latencies=(10, 10, 10), jitter=0, loss=0):
    samples = [
        SimpleNamespace(
            id=index,
            device_id=3,
            checked_at=NOW - timedelta(seconds=(3 - index) * 30 + 1),
            status="ONLINE",
            response_time_ms=latency,
            jitter_ms=jitter,
            packet_loss_percent=loss,
        )
        for index, latency in enumerate(latencies)
    ]
    return evaluate_score_window(samples, device_id=3, now=NOW, interval_seconds=30)


@pytest.mark.parametrize(
    ("kind", "field"),
    [
        ("health", "health_score"),
        ("gaming", "gaming_score"),
        ("streaming", "streaming_score"),
        ("video", "video_call_score"),
    ],
)
def test_scores_respond_to_measured_degradation(kind, field):
    good = calculate_measured_score(window(), kind)
    poor = calculate_measured_score(window((200, 220, 250), jitter=50, loss=10), kind)

    assert good["available"] is True
    assert poor[field] < good[field]
    assert poor["inputs"]["latency_ms"] == 250
    assert poor["inputs"]["jitter_ms"] == 50
    assert poor["inputs"]["packet_loss_percent"] == 10


@pytest.mark.parametrize("kind", ["health", "gaming", "streaming", "video"])
def test_missing_data_has_no_score_or_inputs(kind):
    empty = evaluate_score_window([], device_id=3, now=NOW, interval_seconds=30)

    result = calculate_measured_score(empty, kind)

    assert result["available"] is False
    assert result["inputs"] is None
    assert result["data_quality"]["status"] == "NO_DATA"
    assert all(value is None for key, value in result.items() if key.endswith("_score"))


def test_health_stability_uses_measured_latency_spread():
    stable = calculate_measured_score(window(), "health")
    variable = calculate_measured_score(window((10, 50, 90)), "health")

    assert stable["stability_score"] == 100
    assert variable["stability_score"] == 20
    assert variable["inputs"]["latency_spread_ms"] == 80
    assert variable["health_score"] < stable["health_score"]


def test_zero_inputs_are_preserved():
    result = calculate_measured_score(window((0, 0, 0)), "video")

    assert result["available"] is True
    assert result["inputs"]["latency_ms"] == 0
    assert result["inputs"]["jitter_ms"] == 0
    assert result["inputs"]["packet_loss_percent"] == 0


def test_unknown_score_is_rejected():
    with pytest.raises(ValueError, match="Unknown"):
        calculate_measured_score(window(), "unknown")
