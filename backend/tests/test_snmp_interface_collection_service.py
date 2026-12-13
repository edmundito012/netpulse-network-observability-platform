import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from app.repositories.device_snmp_interface_sample_repository import (
    DeviceSNMPInterfaceSampleRepository,
)
from app.services import snmp_interface_collection_service as module


def interface_sample():
    return {
        "interface_index": 7,
        "description": "Ethernet",
        "name": "eth0",
        "oper_status": 1,
        "in_octets": 2**64 - 1,
        "out_octets": 123,
    }


def session_context(db):
    context = Mock()
    context.__enter__ = Mock(return_value=db)
    context.__exit__ = Mock(return_value=False)
    return context


def configure_collection(monkeypatch, responses, persistence_error=False):
    discovery = Mock()
    writes = [Mock(), Mock()]
    contexts = [
        session_context(discovery),
        *(session_context(db) for db in writes),
    ]
    factory = Mock(side_effect=contexts)
    monkeypatch.setattr(module, "SessionLocal", factory)
    monkeypatch.setattr(
        module.DeviceRepository,
        "get_all",
        Mock(
            return_value=[
                SimpleNamespace(
                    id=1, ip_address="192.0.2.1", snmp_enabled=True, snmp_port=None
                ),
                SimpleNamespace(
                    id=2, ip_address="192.0.2.2", snmp_enabled=True, snmp_port=None
                ),
            ]
        ),
    )

    async def get_interfaces(address, *, port=None):
        response = responses[address]
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(
        module.SNMPInterfaceService,
        "get_interfaces",
        AsyncMock(side_effect=get_interfaces),
    )
    persist = Mock()
    if persistence_error:
        persist.side_effect = [RuntimeError("write failed"), []]
    monkeypatch.setattr(
        module.DeviceSNMPInterfaceSampleRepository,
        "add_collection",
        persist,
    )
    return factory, writes, persist


def test_repository_preserves_counter64_and_shared_timestamp():
    db = Mock()
    collected_at = datetime.now(UTC)

    samples = DeviceSNMPInterfaceSampleRepository.add_collection(
        db, 17, [interface_sample()], collected_at
    )

    assert samples[0].device_id == 17
    assert samples[0].in_octets == 2**64 - 1
    assert samples[0].collected_at == collected_at
    db.add_all.assert_called_once_with(samples)
    db.flush.assert_called_once()
    db.commit.assert_not_called()


def test_timeout_does_not_block_another_device(monkeypatch):
    factory, writes, persist = configure_collection(
        monkeypatch,
        {
            "192.0.2.1": ValueError("timeout"),
            "192.0.2.2": [interface_sample()],
        },
    )

    asyncio.run(module.collect_snmp_interface_samples_async())

    assert factory.call_count == 2
    assert persist.call_count == 1
    assert persist.call_args.kwargs["device_id"] == 2
    assert persist.call_args.kwargs["collected_at"].tzinfo == UTC
    writes[0].commit.assert_called_once()


def test_empty_collection_is_not_persisted(monkeypatch):
    factory, writes, persist = configure_collection(
        monkeypatch,
        {"192.0.2.1": [], "192.0.2.2": []},
    )

    asyncio.run(module.collect_snmp_interface_samples_async())

    assert factory.call_count == 1
    persist.assert_not_called()
    for db in writes:
        db.commit.assert_not_called()


def test_write_failure_does_not_block_another_device(monkeypatch):
    _, writes, persist = configure_collection(
        monkeypatch,
        {
            "192.0.2.1": [interface_sample()],
            "192.0.2.2": [interface_sample()],
        },
        persistence_error=True,
    )

    asyncio.run(module.collect_snmp_interface_samples_async())

    assert persist.call_count == 2
    writes[0].commit.assert_not_called()
    writes[1].commit.assert_called_once()


def test_collection_reports_partial_result(monkeypatch):
    configure_collection(
        monkeypatch,
        {
            "192.0.2.1": ValueError("timeout"),
            "192.0.2.2": [interface_sample()],
        },
    )

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 1, 1)


def test_collection_reports_devices_without_samples(monkeypatch):
    configure_collection(
        monkeypatch,
        {"192.0.2.1": [], "192.0.2.2": []},
    )

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 0, 2)


def test_collection_reports_persistence_failure(monkeypatch):
    configure_collection(
        monkeypatch,
        {
            "192.0.2.1": [interface_sample()],
            "192.0.2.2": [interface_sample()],
        },
        persistence_error=True,
    )

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 1, 1)


def test_collection_without_devices_reports_empty_result(monkeypatch):
    configure_collection(monkeypatch, {})
    monkeypatch.setattr(module.DeviceRepository, "get_all", Mock(return_value=[]))

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (0, 0, 0)


def test_collection_reports_full_success(monkeypatch):
    configure_collection(
        monkeypatch,
        {
            "192.0.2.1": [interface_sample()],
            "192.0.2.2": [interface_sample()],
        },
    )

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (2, 2, 0)


def test_disabled_interface_device_is_not_polled_or_counted(monkeypatch):
    _, _, persist = configure_collection(
        monkeypatch,
        {"192.0.2.2": [interface_sample()]},
    )
    devices = module.DeviceRepository.get_all.return_value
    devices[0].snmp_enabled = False
    devices[1].snmp_port = 2161

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (1, 1, 0)
    module.SNMPInterfaceService.get_interfaces.assert_awaited_once_with(
        "192.0.2.2", port=2161
    )
    assert persist.call_args.kwargs["device_id"] == 2


def test_all_interface_devices_disabled_reports_empty_result(monkeypatch):
    _, _, persist = configure_collection(monkeypatch, {})
    for device in module.DeviceRepository.get_all.return_value:
        device.snmp_enabled = False

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert (result.attempted, result.succeeded, result.failed) == (0, 0, 0)
    module.SNMPInterfaceService.get_interfaces.assert_not_awaited()
    persist.assert_not_called()


def test_interface_devices_use_individual_ports(monkeypatch):
    configure_collection(
        monkeypatch,
        {
            "192.0.2.1": [interface_sample()],
            "192.0.2.2": [interface_sample()],
        },
    )
    devices = module.DeviceRepository.get_all.return_value
    devices[0].snmp_port = 161
    devices[1].snmp_port = 1161

    result = asyncio.run(module.collect_snmp_interface_samples_async())

    assert result.succeeded == 2
    calls = module.SNMPInterfaceService.get_interfaces.await_args_list
    assert {(call.args[0], call.kwargs["port"]) for call in calls} == {
        ("192.0.2.1", 161),
        ("192.0.2.2", 1161),
    }
