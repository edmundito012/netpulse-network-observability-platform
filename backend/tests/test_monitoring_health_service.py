"""Freshness and collection outcomes are separate health signals."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.services.monitoring_health_service import evaluate_monitoring_health

NOW = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)


def state(status="SUCCESS", age=10, **changes):
    values = {
        "task_name": "ping",
        "status": status,
        "started_at": NOW - timedelta(seconds=age),
        "finished_at": NOW - timedelta(seconds=1),
        "last_success_at": NOW - timedelta(seconds=5),
        "duration_seconds": 1.0,
        "attempted_count": 2,
        "succeeded_count": 2,
        "failed_count": 0,
        "consecutive_failures": 0,
    }
    values.update(changes)
    return SimpleNamespace(**values)


@pytest.mark.parametrize(
    ("status", "age", "health", "overall"),
    [
        ("SUCCESS", 10, "healthy", "healthy"),
        ("PARTIAL", 10, "partial", "degraded"),
        ("FAILED", 10, "failed", "degraded"),
        ("EMPTY", 10, "idle", "idle"),
        ("RUNNING", 10, "running", "running"),
        ("SUCCESS", 90, "healthy", "healthy"),
        ("SUCCESS", 91, "stale", "degraded"),
        ("RUNNING", 91, "stuck", "degraded"),
        ("SUCCESS", -1, "clock_error", "degraded"),
    ],
)
def test_execution_health(status, age, health, overall):
    result = evaluate_monitoring_health([state(status, age)], NOW, {"ping": 30})

    assert result["status"] == overall
    assert result["tasks"][0]["health"] == health


def test_missing_task_is_not_healthy():
    result = evaluate_monitoring_health([], NOW, {"ping": 30})

    assert result["status"] == "degraded"
    assert result["tasks"][0]["status"] == "NEVER_RUN"
    assert result["tasks"][0]["age_seconds"] is None


def test_recent_partial_execution_preserves_last_full_success():
    previous_success = NOW - timedelta(days=1)
    result = evaluate_monitoring_health(
        [
            state(
                "PARTIAL",
                last_success_at=previous_success,
                succeeded_count=1,
                failed_count=1,
            )
        ],
        NOW,
        {"ping": 30},
    )

    task = result["tasks"][0]
    assert task["health"] == "partial"
    assert task["last_success_at"] == previous_success
    assert task["succeeded_count"] == 1
    assert task["failed_count"] == 1


def test_recent_finish_does_not_hide_overdue_cycle():
    result = evaluate_monitoring_health(
        [state(age=120, finished_at=NOW)], NOW, {"ping": 30}
    )

    assert result["tasks"][0]["health"] == "stale"


def test_future_finish_is_reported():
    result = evaluate_monitoring_health(
        [state(finished_at=NOW + timedelta(seconds=5))],
        NOW,
        {"ping": 30},
    )

    assert result["tasks"][0]["health"] == "clock_error"


def test_each_expected_task_is_evaluated():
    result = evaluate_monitoring_health([state()], NOW, {"ping": 30, "snmp": 60})

    assert result["status"] == "degraded"
    assert len(result["tasks"]) == 2
    assert result["tasks"][1]["stale_after_seconds"] == 180
    assert result["tasks"][1]["health"] == "never_run"
