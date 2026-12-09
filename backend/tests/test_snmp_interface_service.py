import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from app.services import snmp_interface_service as module
from app.services.snmp_interface_service import SNMPInterfaceService


def install_agent(monkeypatch, columns, error=None, status=None):
    engine = Mock()
    monkeypatch.setattr(
        module,
        "get_cmd",
        AsyncMock(
            side_effect=[
                (None, 0, 0, [(None, 10000)]),
                (None, 0, 0, [(None, 10100)]),
            ]
        ),
    )
    transport = AsyncMock(return_value=object())
    calls = []

    monkeypatch.setattr(module, "SnmpEngine", Mock(return_value=engine))
    monkeypatch.setattr(
        module,
        "UdpTransportTarget",
        Mock(create=transport),
    )
    monkeypatch.setattr(module, "ObjectIdentity", lambda oid: oid)
    monkeypatch.setattr(module, "ObjectType", lambda identity: identity)

    async def walk(*args, **options):
        root = args[4]
        calls.append((root, options))
        if error or status:
            yield error, status, 1, ()
            return
        for index, value in columns.get(root, {}).items():
            oid = tuple(int(part) for part in root.split(".")) + (index,)
            yield None, 0, 0, ((oid, value),)

    monkeypatch.setattr(module, "walk_cmd", walk)
    return engine, transport, calls


def interface_columns(index=7, in_octets=2**64 - 1):
    oids = SNMPInterfaceService.COLUMN_OIDS
    return {
        oids["description"]: {index: "Ethernet interface"},
        oids["oper_status"]: {index: 1},
        oids["name"]: {index: "eth0"},
        oids["in_octets"]: {index: in_octets},
        oids["out_octets"]: {index: 123},
        oids["discontinuity_ticks"]: {index: 0},
    }


def test_collects_sparse_index_and_full_counter64(monkeypatch):
    engine, transport, calls = install_agent(monkeypatch, interface_columns())

    result = asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10", port=1161))

    assert result == [
        {
            "interface_index": 7,
            "description": "Ethernet interface",
            "name": "eth0",
            "oper_status": 1,
            "in_octets": 2**64 - 1,
            "out_octets": 123,
            "agent_uptime_ticks": 10100,
            "discontinuity_ticks": 0,
        }
    ]
    transport.assert_awaited_once_with(
        ("192.0.2.10", 1161),
        timeout=module.settings.SNMP_TIMEOUT_SECONDS,
        retries=module.settings.SNMP_RETRIES,
    )
    assert len(calls) == 6
    for _, options in calls:
        assert options["lexicographicMode"] is False
        assert options["maxRows"] == 129
        assert options["maxCalls"] == 129
    engine.close_dispatcher.assert_called_once()


def test_falls_back_to_description_when_name_is_missing(monkeypatch):
    columns = interface_columns()
    columns[SNMPInterfaceService.COLUMN_OIDS["name"]] = {}
    install_agent(monkeypatch, columns)

    result = asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    assert result[0]["name"] == "Ethernet interface"


def test_rejects_missing_counter(monkeypatch):
    columns = interface_columns()
    columns[SNMPInterfaceService.COLUMN_OIDS["out_octets"]] = {}
    engine, _, _ = install_agent(monkeypatch, columns)

    with pytest.raises(ValueError, match="Incomplete interface data"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    engine.close_dispatcher.assert_called_once()


@pytest.mark.parametrize("counter", [-1, 2**64])
def test_rejects_out_of_range_counter(monkeypatch, counter):
    install_agent(monkeypatch, interface_columns(in_octets=counter))

    with pytest.raises(ValueError, match="Invalid Counter64"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))


def test_rejects_invalid_operational_status(monkeypatch):
    columns = interface_columns()
    columns[SNMPInterfaceService.COLUMN_OIDS["oper_status"]] = {7: 8}
    install_agent(monkeypatch, columns)

    with pytest.raises(ValueError, match="operational status"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))


def test_propagates_timeout_and_closes_engine(monkeypatch):
    engine, _, _ = install_agent(monkeypatch, {}, error="request timed out")

    with pytest.raises(ValueError, match="request timed out"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    engine.close_dispatcher.assert_called_once()


def test_rejects_interface_limit_overflow(monkeypatch):
    root = SNMPInterfaceService.COLUMN_OIDS["description"]
    install_agent(
        monkeypatch,
        {root: {index: "eth" for index in range(1, 130)}},
    )

    with pytest.raises(ValueError, match="limit exceeded"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))


def test_empty_agent_returns_no_interfaces(monkeypatch):
    install_agent(monkeypatch, {})

    assert asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10")) == []


def test_rejects_agent_restart_during_collection(monkeypatch):
    engine, _, _ = install_agent(monkeypatch, interface_columns())
    monkeypatch.setattr(
        module,
        "get_cmd",
        AsyncMock(
            side_effect=[
                (None, 0, 0, [(None, 10000)]),
                (None, 0, 0, [(None, 100)]),
            ]
        ),
    )

    with pytest.raises(ValueError, match="uptime decreased"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    engine.close_dispatcher.assert_called_once()


def test_missing_discontinuity_preserves_counters(monkeypatch):
    columns = interface_columns()
    columns[SNMPInterfaceService.COLUMN_OIDS["discontinuity_ticks"]] = {}
    install_agent(monkeypatch, columns)

    result = asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    assert result[0]["in_octets"] == 2**64 - 1
    assert result[0]["discontinuity_ticks"] is None


def test_missing_uptime_preserves_counters_without_continuity(monkeypatch):
    install_agent(monkeypatch, interface_columns())
    monkeypatch.setattr(
        module,
        "get_cmd",
        AsyncMock(return_value=(None, 0, 0, [])),
    )

    result = asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    assert result[0]["agent_uptime_ticks"] is None
    assert result[0]["discontinuity_ticks"] == 0


def test_uptime_request_error_closes_engine(monkeypatch):
    engine, _, _ = install_agent(monkeypatch, interface_columns())
    monkeypatch.setattr(
        module,
        "get_cmd",
        AsyncMock(return_value=("uptime timeout", 0, 0, [])),
    )

    with pytest.raises(ValueError, match="uptime timeout"):
        asyncio.run(SNMPInterfaceService.get_interfaces("192.0.2.10"))

    engine.close_dispatcher.assert_called_once()
