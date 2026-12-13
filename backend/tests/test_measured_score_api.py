from datetime import UTC, datetime, timedelta
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.services.score_data_quality_service import evaluate_score_window

NOW = datetime(2026, 12, 13, 18, tzinfo=UTC)

ENDPOINTS = [
    ("network_health_score", "/analytics/health-score", "health_score"),
    ("gaming_experience", "/gaming/experience", "gaming_score"),
    ("streaming_experience", "/streaming/experience", "streaming_score"),
    ("video_call_experience", "/video-calls/experience", "video_call_score"),
]


def make_window(reason="READY", explicit=False, zero=False):
    samples = [
        SimpleNamespace(
            id=index,
            device_id=3,
            checked_at=NOW - timedelta(seconds=age),
            status="ONLINE",
            response_time_ms=0 if zero else 10,
            jitter_ms=0,
            packet_loss_percent=0,
        )
        for index, age in enumerate((70, 40, 10), start=1)
    ]
    if reason == "NO_DATA":
        samples = []
    elif reason == "STALE":
        for sample in samples:
            sample.checked_at -= timedelta(seconds=100)
    elif reason == "FUTURE_TIMESTAMP":
        samples[-1].checked_at = NOW + timedelta(seconds=1)
    elif reason == "INCOMPLETE":
        samples[-1].jitter_ms = None
    elif reason == "INSUFFICIENT_SAMPLES":
        samples = samples[-1:]

    window = evaluate_score_window(
        samples,
        device_id=3,
        now=NOW,
        interval_seconds=30,
    )
    window.metadata.update(
        selection="explicit_device" if explicit else "latest_metric_device",
        sample_limit=100,
    )
    assert window.metadata["status"] == reason
    return window


@pytest.fixture(params=ENDPOINTS, ids=lambda item: item[0])
def endpoint(request, monkeypatch):
    module_name, path, score_key = request.param
    module = import_module(f"app.api.{module_name}")
    query = Mock(return_value=make_window())
    monkeypatch.setattr(module, "get_score_data_window", query)

    db = object()
    app = FastAPI()
    app.include_router(module.router)
    app.include_router(module.router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: db

    with TestClient(app) as client:
        yield client, query, db, path, score_key


@pytest.mark.parametrize("prefix", ["", "/api/v1"])
def test_ready_response_contains_measured_inputs(endpoint, prefix):
    client, query, db, path, score_key = endpoint

    response = client.get(prefix + path)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["available"] is True
    assert 0 <= data[score_key] <= 100
    assert data["data_quality"]["status"] == "READY"
    assert data["data_quality"]["device_id"] == 3
    assert data["data_quality"]["complete_samples"] == 3
    assert data["data_quality"]["selection"] == "latest_metric_device"
    assert data["data_quality"]["latest_sample_at"].endswith("Z")
    assert data["inputs"]["latency_ms"] == 10
    assert data["inputs"]["packet_loss_percent"] == 0
    query.assert_called_once_with(db, device_id=None)


@pytest.mark.parametrize(
    "reason",
    [
        "NO_DATA",
        "STALE",
        "FUTURE_TIMESTAMP",
        "INCOMPLETE",
        "INSUFFICIENT_SAMPLES",
    ],
)
def test_unavailable_response_has_reason_and_no_recommendations(endpoint, reason):
    client, query, _, path, score_key = endpoint
    query.return_value = make_window(reason)

    response = client.get(path)

    assert response.status_code == 200
    data = response.json()
    assert data["available"] is False
    assert data["data_quality"]["status"] == reason
    assert data[score_key] is None
    assert data["inputs"] is None
    for key, value in data.items():
        if key not in {"available", "data_quality", "inputs"}:
            assert value is None, (key, value)


def test_explicit_device_is_forwarded(endpoint):
    client, query, db, path, _ = endpoint
    query.return_value = make_window(explicit=True)

    response = client.get(path, params={"device_id": 3})

    assert response.status_code == 200
    assert response.json()["data_quality"]["selection"] == "explicit_device"
    query.assert_called_once_with(db, device_id=3)


def test_zero_measurements_remain_available(endpoint):
    client, query, _, path, score_key = endpoint
    query.return_value = make_window(zero=True)

    response = client.get(path)

    assert response.status_code == 200
    data = response.json()
    assert data["available"] is True
    assert data[score_key] is not None
    assert data["inputs"]["latency_ms"] == 0
    assert data["inputs"]["jitter_ms"] == 0
    assert data["inputs"]["packet_loss_percent"] == 0


@pytest.mark.parametrize("device_id", ["0", "-1", "abc", "1.5"])
def test_invalid_device_is_rejected_before_collection_query(endpoint, device_id):
    client, query, _, path, _ = endpoint

    response = client.get(path, params={"device_id": device_id})

    assert response.status_code == 422
    query.assert_not_called()
