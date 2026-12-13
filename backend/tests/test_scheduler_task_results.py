"""Monitoring outcomes must reflect collection and persistence results."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.services import scheduler_service as module


@pytest.fixture
def collection(monkeypatch):
    db = Mock()
    monkeypatch.setattr(module, "SessionLocal", Mock(return_value=db))
    devices = [
        SimpleNamespace(
            id=index,
            name=f"device-{index}",
            ip_address=f"192.0.2.{index}",
            snmp_enabled=True,
            snmp_port=None,
            status=module.DeviceStatus.ONLINE,
        )
        for index in (1, 2)
    ]
    discovery = Mock(return_value=devices)
    monkeypatch.setattr(module.DeviceRepository, "get_all", discovery)
    monkeypatch.setattr(module, "update_device_state", Mock())
    monkeypatch.setattr(module, "update_device_status_metrics", Mock())

    for name in (
        "DeviceMetricRepository",
        "DeviceEventRepository",
        "DeviceSNMPSystemSnapshotRepository",
        "AlertService",
        "LatencyAlertService",
        "FlappingAlertService",
        "DeviceAvailabilityAlertService",
    ):
        monkeypatch.setattr(module, name, Mock())

    monkeypatch.setattr(
        module.DeviceStatusConfirmationService,
        "confirm",
        Mock(side_effect=lambda **kwargs: kwargs["observed_status"]),
    )
    return db, discovery


@pytest.mark.parametrize(
    "collector",
    [
        module.monitor_devices_async,
        module.collect_snmp_system_snapshots_async,
    ],
)
def test_empty_inventory_reports_empty_result(collection, collector):
    db, discovery = collection
    discovery.return_value = []

    result = asyncio.run(collector())

    assert (result.attempted, result.succeeded, result.failed) == (0, 0, 0)
    db.close.assert_called_once()


@pytest.mark.parametrize(
    "collector",
    [
        module.monitor_devices_async,
        module.collect_snmp_system_snapshots_async,
    ],
)
def test_discovery_failure_is_propagated(collection, collector):
    db, discovery = collection
    discovery.side_effect = RuntimeError("discovery failed")

    with pytest.raises(RuntimeError, match="discovery failed"):
        asyncio.run(collector())

    db.rollback.assert_called_once()
    db.close.assert_called_once()


def ping_result(device_id, status):
    return {
        "device_id": device_id,
        "status": status,
        "response_time_ms": None,
        "packet_loss_percent": 100.0,
        "jitter_ms": None,
    }


def test_offline_devices_are_successful_measurements(collection, monkeypatch):
    monkeypatch.setattr(
        module,
        "ping_device_task",
        AsyncMock(
            side_effect=[
                ping_result(1, module.DeviceStatus.OFFLINE),
                ping_result(2, module.DeviceStatus.OFFLINE),
            ]
        ),
    )

    result = asyncio.run(module.monitor_devices_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 2, 0)
    assert module.DeviceMetricRepository.create.call_count == 2


def test_ping_exception_reports_partial_result(collection, monkeypatch):
    monkeypatch.setattr(
        module,
        "ping_device_task",
        AsyncMock(
            side_effect=[
                RuntimeError("ping failed"),
                ping_result(2, module.DeviceStatus.OFFLINE),
            ]
        ),
    )

    result = asyncio.run(module.monitor_devices_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 1, 1)
    assert module.DeviceMetricRepository.create.call_count == 1


def test_snmp_unavailable_reports_partial_result(collection, monkeypatch):
    monkeypatch.setattr(
        module,
        "collect_snmp_for_device",
        AsyncMock(
            side_effect=[
                {"device_id": 1, "success": False, "error": "timeout"},
                {
                    "device_id": 2,
                    "success": True,
                    "system_info": {"sysname": "router"},
                },
            ]
        ),
    )

    result = asyncio.run(module.collect_snmp_system_snapshots_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 1, 1)
    module.DeviceSNMPSystemSnapshotRepository.create.assert_called_once()


@pytest.mark.parametrize(
    "collector",
    [
        module.monitor_devices_async,
        module.collect_snmp_system_snapshots_async,
    ],
)
def test_commit_failure_cannot_report_success(collection, collector):
    db, discovery = collection
    discovery.return_value = []
    db.commit.side_effect = RuntimeError("commit failed")

    with pytest.raises(RuntimeError, match="commit failed"):
        asyncio.run(collector())

    db.rollback.assert_called_once()
    db.close.assert_called_once()


def test_disabled_system_device_is_not_polled_or_counted(collection, monkeypatch):
    _, discovery = collection
    devices = discovery.return_value
    devices[0].snmp_enabled = False
    collect = AsyncMock(
        return_value={
            "device_id": 2,
            "success": True,
            "system_info": {"sysname": "router"},
        }
    )
    monkeypatch.setattr(module, "collect_snmp_for_device", collect)

    result = asyncio.run(module.collect_snmp_system_snapshots_async())

    assert (result.attempted, result.succeeded, result.failed) == (1, 1, 0)
    collect.assert_awaited_once_with(devices[1])


def test_all_system_devices_disabled_reports_empty_result(collection, monkeypatch):
    _, discovery = collection
    for device in discovery.return_value:
        device.snmp_enabled = False
    collect = AsyncMock()
    monkeypatch.setattr(module, "collect_snmp_for_device", collect)

    result = asyncio.run(module.collect_snmp_system_snapshots_async())

    assert (result.attempted, result.succeeded, result.failed) == (0, 0, 0)
    collect.assert_not_awaited()
    module.DeviceSNMPSystemSnapshotRepository.create.assert_not_called()


@pytest.mark.parametrize("port", [None, 161, 2161])
def test_system_collection_passes_device_port(collection, monkeypatch, port):
    _, discovery = collection
    device = discovery.return_value[0]
    device.snmp_port = port
    read = AsyncMock(return_value={"sysname": "router"})
    monkeypatch.setattr(module.SNMPService, "get_system_info", read)

    result = asyncio.run(module.collect_snmp_for_device(device))

    assert result["success"] is True
    read.assert_awaited_once_with(ip_address=device.ip_address, port=port)
