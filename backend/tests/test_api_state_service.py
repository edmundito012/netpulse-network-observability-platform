"""API refresh behavior without monitoring or network requests."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.core import device_state_cache
from app.models.device import DeviceStatus
from app.services import api_state_service


def test_load_states_preserves_confirmed_status_and_sample_timestamp():
    device = SimpleNamespace(
        id=3,
        name="Simulator",
        ip_address="192.0.2.3",
        status=DeviceStatus.ONLINE,
    )
    metric = SimpleNamespace(
        checked_at=datetime(2026, 12, 13, 14, 0),
        response_time_ms=None,
        packet_loss_percent=100.0,
        jitter_ms=None,
    )
    db = Mock()
    db.execute.return_value = [(device, metric)]

    states = api_state_service.load_device_states(db)

    assert states[3]["status"] == DeviceStatus.ONLINE
    assert states[3]["packet_loss_percent"] == 100.0
    assert states[3]["last_checked_at"] == "2026-12-13T14:00:00+00:00"
    db.execute.assert_called_once()


def test_load_states_skips_devices_without_measurements():
    db = Mock()
    db.execute.return_value = [(SimpleNamespace(id=4), None)]

    assert api_state_service.load_device_states(db) == {}


def test_load_states_preserves_aware_timestamp():
    device = SimpleNamespace(
        id=3, name="Simulator", ip_address="192.0.2.3", status="ONLINE"
    )
    metric = SimpleNamespace(
        checked_at=datetime(2026, 12, 13, tzinfo=UTC),
        response_time_ms=0.0,
        packet_loss_percent=0.0,
        jitter_ms=0.0,
    )
    db = Mock()
    db.execute.return_value = [(device, metric)]

    states = api_state_service.load_device_states(db)

    assert states[3]["response_time_ms"] == 0.0
    assert states[3]["last_checked_at"] == metric.checked_at.isoformat()


def test_snapshot_replacement_removes_deleted_devices(monkeypatch):
    monkeypatch.setattr(device_state_cache, "device_state_cache", {99: {}})

    device_state_cache.replace_device_states({3: {"status": "ONLINE"}})

    assert device_state_cache.get_all_device_states() == {3: {"status": "ONLINE"}}


@pytest.mark.asyncio
async def test_broadcast_uses_refreshed_database_snapshots(monkeypatch):
    overview = {"total_devices": 1}
    states = {3: {"status": "ONLINE"}}
    refresh = Mock(return_value=(overview, states))
    dashboard = AsyncMock()
    devices = AsyncMock()
    monkeypatch.setattr(api_state_service, "refresh_api_state", refresh)
    monkeypatch.setattr(api_state_service.dashboard_manager, "broadcast", dashboard)
    monkeypatch.setattr(api_state_service.device_state_manager, "broadcast", devices)

    await api_state_service.refresh_and_broadcast()

    refresh.assert_called_once_with()
    dashboard.assert_awaited_once_with(overview)
    devices.assert_awaited_once_with(states)
