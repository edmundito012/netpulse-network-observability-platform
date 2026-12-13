"""Device selection must remain coherent and preserve unusable latest data."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.analytics import SortDirection
from app.services import score_data_query_service as module

NOW = datetime(2026, 12, 13, 18, 0, tzinfo=UTC)


@pytest.fixture
def query(monkeypatch):
    db = Mock()
    db.scalar.return_value = NOW
    repository = Mock()
    repository.get_latest_device_id.return_value = 3
    repository.get_window.return_value = []
    monkeypatch.setattr(module, "DeviceMetricRepository", repository)
    monkeypatch.setattr(module.settings, "MONITOR_INTERVAL_SECONDS", 30)
    return db, repository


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


def test_default_selects_one_latest_device(query):
    db, repository = query
    repository.get_window.return_value = [sample(1, 70), sample(2, 40), sample(3, 10)]

    result = module.get_score_data_window(db)

    assert result.available
    assert result.metadata["device_id"] == 3
    assert result.metadata["selection"] == "latest_metric_device"
    repository.get_window.assert_called_once_with(
        db,
        device_id=3,
        limit=100,
        sort_direction=SortDirection.ASCENDING,
    )


def test_explicit_device_does_not_use_default_selection(query):
    db, repository = query

    result = module.get_score_data_window(db, device_id=17)

    repository.get_latest_device_id.assert_not_called()
    assert repository.get_window.call_args.kwargs["device_id"] == 17
    assert result.metadata["device_id"] == 17
    assert result.metadata["status"] == "NO_DATA"


def test_empty_database_does_not_query_another_series(query):
    db, repository = query
    repository.get_latest_device_id.return_value = None

    result = module.get_score_data_window(db)

    repository.get_window.assert_not_called()
    assert result.metadata["device_id"] is None
    assert result.metadata["status"] == "NO_DATA"


@pytest.mark.parametrize(
    ("age", "status"),
    [(91, "STALE"), (-1, "FUTURE_TIMESTAMP")],
)
def test_latest_bad_timestamp_is_not_hidden(query, age, status):
    db, repository = query
    repository.get_window.return_value = [sample(1, age)]

    result = module.get_score_data_window(db)

    assert not result.available
    assert result.metadata["status"] == status


def test_database_clock_is_read_after_samples(query):
    db, repository = query
    events = []
    repository.get_window.side_effect = lambda *args, **kwargs: (
        events.append("samples") or []
    )
    db.scalar.side_effect = lambda statement: events.append("clock") or NOW

    module.get_score_data_window(db)

    assert events == ["samples", "clock"]


@pytest.mark.parametrize("device_id", [0, -1, True, "3"])
def test_invalid_device_is_rejected_before_query(query, device_id):
    db, repository = query

    with pytest.raises(ValueError, match="positive integer"):
        module.get_score_data_window(db, device_id=device_id)

    repository.get_window.assert_not_called()
    repository.get_latest_device_id.assert_not_called()
