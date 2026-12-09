from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

from app.services import snmp_interface_traffic_query_service as module


def sample(interface_index=2, **changes):
    values = {
        "device_id": 3,
        "interface_index": interface_index,
        "name": f"eth{interface_index}",
        "oper_status": 1,
        "collected_at": datetime(2026, 12, 9, tzinfo=UTC),
        "in_octets": Decimal(1000),
        "out_octets": Decimal(2000),
        "agent_uptime_ticks": Decimal(10000),
        "discontinuity_ticks": Decimal(0),
    }
    values.update(changes)
    return SimpleNamespace(**values)


def query(monkeypatch, samples):
    repository = Mock(return_value=samples)
    monkeypatch.setattr(
        module.DeviceSNMPInterfaceSampleRepository,
        "get_latest_pairs_by_device",
        repository,
    )
    db = Mock()
    result = module.get_latest_interface_traffic(db, 3)
    repository.assert_called_once_with(db, 3)
    return result


def test_query_calculates_bps_and_mbps(monkeypatch):
    previous = sample()
    current = sample(
        collected_at=previous.collected_at + timedelta(seconds=10),
        in_octets=Decimal(2000),
        out_octets=Decimal(4000),
        agent_uptime_ticks=Decimal(11000),
    )

    result = query(monkeypatch, [current, previous])

    assert result[0]["in_bps"] == Decimal(800)
    assert result[0]["out_bps"] == Decimal(1600)
    assert result[0]["in_mbps"] == Decimal("0.0008")
    assert result[0]["out_mbps"] == Decimal("0.0016")
    assert result[0]["collected_at"] == current.collected_at


def test_query_first_sample_returns_null_rates(monkeypatch):
    result = query(monkeypatch, [sample()])

    assert result[0]["in_bps"] is None
    assert result[0]["out_bps"] is None
    assert result[0]["in_mbps"] is None
    assert result[0]["out_mbps"] is None


def test_query_does_not_mix_interfaces(monkeypatch):
    result = query(monkeypatch, [sample(7), sample(2)])

    assert [row["interface_index"] for row in result] == [2, 7]
    assert all(row["in_bps"] is None for row in result)


def test_query_old_metadata_returns_null_rates(monkeypatch):
    previous = sample(agent_uptime_ticks=None, discontinuity_ticks=None)
    current = sample(
        collected_at=previous.collected_at + timedelta(seconds=10),
        agent_uptime_ticks=Decimal(11000),
    )

    result = query(monkeypatch, [current, previous])

    assert result[0]["in_bps"] is None


def test_query_restart_returns_null_rates(monkeypatch):
    previous = sample()
    current = sample(
        collected_at=previous.collected_at + timedelta(seconds=10),
        agent_uptime_ticks=Decimal(100),
    )

    result = query(monkeypatch, [current, previous])

    assert result[0]["in_bps"] is None
    assert result[0]["out_bps"] is None


def test_query_empty_device_returns_empty_list(monkeypatch):
    assert query(monkeypatch, []) == []
