from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import devices
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import UserRole

NOW = datetime(2026, 12, 9, 22, 0, tzinfo=UTC)


@pytest.fixture
def api(monkeypatch):
    application = FastAPI()
    application.include_router(devices.router)
    application.include_router(devices.router, prefix="/api/v1")

    class FrozenDateTime:
        @classmethod
        def now(cls, tz):
            return NOW

    monkeypatch.setattr(devices, "datetime", FrozenDateTime)
    monkeypatch.setattr(devices.settings, "SNMP_INTERVAL_SECONDS", 60)

    db = Mock()
    application.dependency_overrides[get_db] = lambda: db

    repository = Mock(return_value=SimpleNamespace(id=3))
    query = Mock(return_value=[])
    monkeypatch.setattr(devices.DeviceRepository, "get_by_id", repository)
    monkeypatch.setattr(devices, "get_latest_interface_traffic", query)

    with TestClient(application) as client:
        yield application, client, db, repository, query


def authenticate(application, role):
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, role=role
    )


def traffic_row(age=10):
    return {
        "device_id": 3,
        "interface_index": 2,
        "name": "eth0",
        "oper_status": 1,
        "collected_at": NOW - timedelta(seconds=age),
        "in_bps": Decimal("800"),
        "out_bps": Decimal("1600"),
        "in_mbps": Decimal("0.0008"),
        "out_mbps": Decimal("0.0016"),
    }


@pytest.mark.parametrize("prefix", ["", "/api/v1"])
def test_requires_authentication(api, prefix):
    _, client, _, repository, query = api

    response = client.get(f"{prefix}/devices/3/interfaces/traffic")

    assert response.status_code == 401
    repository.assert_not_called()
    query.assert_not_called()


@pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER])
@pytest.mark.parametrize("prefix", ["", "/api/v1"])
def test_allowed_roles_receive_traffic(api, role, prefix):
    application, client, db, repository, query = api
    authenticate(application, role)
    query.return_value = [traffic_row()]

    response = client.get(f"{prefix}/devices/3/interfaces/traffic")

    assert response.status_code == 200
    row = response.json()[0]
    assert row["device_id"] == 3
    assert row["interface_index"] == 2
    assert Decimal(row["in_bps"]) == Decimal(800)
    assert Decimal(row["out_mbps"]) == Decimal("0.0016")
    assert row["age_seconds"] == 10
    assert row["is_stale"] is False
    assert row["timestamp_in_future"] is False
    repository.assert_called_once_with(db, 3)
    query.assert_called_once_with(db, 3)


def test_disallowed_role_is_rejected(api):
    application, client, _, repository, query = api
    authenticate(application, "UNSUPPORTED_ROLE")

    response = client.get("/devices/3/interfaces/traffic")

    assert response.status_code == 403
    repository.assert_not_called()
    query.assert_not_called()


def test_missing_device_returns_404(api):
    application, client, _, repository, query = api
    authenticate(application, UserRole.VIEWER)
    repository.return_value = None

    response = client.get("/devices/999/interfaces/traffic")

    assert response.status_code == 404
    assert response.json() == {"detail": "Device not found"}
    query.assert_not_called()


def test_device_without_samples_returns_empty_list(api):
    application, client, _, _, _ = api
    authenticate(application, UserRole.VIEWER)

    response = client.get("/devices/3/interfaces/traffic")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    ("age", "stale", "future", "reported_age"),
    [
        (180, False, False, 180),
        (181, True, False, 181),
        (-10, False, True, 0),
    ],
)
def test_sample_age_flags(api, age, stale, future, reported_age):
    application, client, _, _, query = api
    authenticate(application, UserRole.VIEWER)
    query.return_value = [traffic_row(age)]

    response = client.get("/devices/3/interfaces/traffic")

    assert response.status_code == 200
    row = response.json()[0]
    assert row["age_seconds"] == reported_age
    assert row["is_stale"] is stale
    assert row["timestamp_in_future"] is future


def test_unavailable_rates_remain_null(api):
    application, client, _, _, query = api
    authenticate(application, UserRole.VIEWER)
    row = traffic_row()
    for field in ("in_bps", "out_bps", "in_mbps", "out_mbps"):
        row[field] = None
    query.return_value = [row]

    response = client.get("/devices/3/interfaces/traffic")

    assert response.status_code == 200
    for field in ("in_bps", "out_bps", "in_mbps", "out_mbps"):
        assert response.json()[0][field] is None
