"""Monitoring failures must not change API readiness semantics."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api import health as module


@pytest.fixture
def client(monkeypatch):
    context = Mock()
    context.__enter__ = Mock(return_value=Mock())
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(module, "SessionLocal", Mock(return_value=context))

    app = FastAPI()
    app.include_router(module.router)
    return TestClient(app)


@pytest.mark.parametrize(
    ("status", "expected_http"),
    [
        ("healthy", 200),
        ("running", 200),
        ("idle", 200),
        ("degraded", 503),
    ],
)
def test_monitoring_response(client, monkeypatch, status, expected_http):
    checked_at = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
    query = Mock(
        return_value={
            "status": status,
            "checked_at": checked_at,
            "tasks": [{"task_name": "monitor_devices", "health": "healthy"}],
        }
    )
    monkeypatch.setattr(module, "get_monitoring_health", query)

    response = client.get("/health/monitoring")

    assert response.status_code == expected_http
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["status"] == status
    assert response.json()["database"] == "ok"
    assert response.json()["checked_at"] == "2026-12-13T15:00:00Z"
    assert len(response.json()["tasks"]) == 1
    query.assert_called_once()


def test_database_failure_does_not_expose_exception(client, monkeypatch):
    monkeypatch.setattr(
        module,
        "get_monitoring_health",
        Mock(side_effect=SQLAlchemyError("private connection details")),
    )

    response = client.get("/health/monitoring")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "database": "error",
        "tasks": [],
    }
    assert "private" not in response.text


def test_session_creation_failure_returns_unavailable(client, monkeypatch):
    monkeypatch.setattr(
        module,
        "SessionLocal",
        Mock(side_effect=SQLAlchemyError("connection failed")),
    )

    response = client.get("/health/monitoring")

    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


def test_api_can_remain_ready_when_monitoring_is_degraded(client, monkeypatch):
    monkeypatch.setattr(
        module,
        "get_monitoring_health",
        Mock(return_value={"status": "degraded", "tasks": []}),
    )
    monkeypatch.setattr(module, "get_database_status", Mock(return_value="ok"))

    assert client.get("/health/monitoring").status_code == 503
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
