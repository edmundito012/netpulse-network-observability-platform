from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services.snmp_interface_traffic_service import (
    InterfaceCounterSample,
    calculate_interface_traffic_rate,
)


def sample():
    return InterfaceCounterSample(
        device_id=3,
        interface_index=2,
        name="eth0",
        collected_at=datetime(2026, 12, 9, tzinfo=UTC),
        in_octets=1000,
        out_octets=2000,
        agent_uptime_ticks=10000,
        discontinuity_ticks=0,
    )


def next_sample(previous, **changes):
    values = {
        "collected_at": previous.collected_at + timedelta(seconds=10),
        "in_octets": 2000,
        "out_octets": 4000,
        "agent_uptime_ticks": 11000,
    }
    values.update(changes)
    return replace(previous, **values)


def test_calculates_input_and_output_bits_per_second():
    previous = sample()
    rate = calculate_interface_traffic_rate(previous, next_sample(previous))

    assert rate is not None
    assert rate.in_bps == Decimal(800)
    assert rate.out_bps == Decimal(1600)


def test_first_sample_has_no_rate():
    assert calculate_interface_traffic_rate(None, sample()) is None


def test_unchanged_counters_produce_zero():
    previous = sample()
    current = next_sample(previous, in_octets=1000, out_octets=2000)

    rate = calculate_interface_traffic_rate(previous, current)

    assert rate is not None
    assert rate.in_bps == rate.out_bps == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"device_id": 4},
        {"interface_index": 7},
        {"name": "replacement"},
        {"agent_uptime_ticks": 100},
        {"agent_uptime_ticks": 10000},
        {"agent_uptime_ticks": None},
        {"discontinuity_ticks": None},
        {"discontinuity_ticks": 10500},
        {"discontinuity_ticks": -1},
        {"agent_uptime_ticks": 2**32},
        {"in_octets": 999},
        {"out_octets": 1999},
        {"in_octets": 2**64},
    ],
)
def test_incompatible_samples_have_no_rate(changes):
    previous = sample()

    assert (
        calculate_interface_traffic_rate(previous, next_sample(previous, **changes))
        is None
    )


@pytest.mark.parametrize("seconds", [0, -10])
def test_nonpositive_elapsed_time_has_no_rate(seconds):
    previous = sample()
    current = next_sample(
        previous,
        collected_at=previous.collected_at + timedelta(seconds=seconds),
    )

    assert calculate_interface_traffic_rate(previous, current) is None


def test_old_sample_without_continuity_metadata_has_no_rate():
    previous = replace(sample(), agent_uptime_ticks=None)
    current = next_sample(sample())

    assert calculate_interface_traffic_rate(previous, current) is None


def test_naive_timestamp_has_no_rate():
    previous = sample()
    current = next_sample(
        previous,
        collected_at=datetime(2026, 12, 9, 0, 0, 10),
    )

    assert calculate_interface_traffic_rate(previous, current) is None


def test_large_counters_preserve_small_differences():
    previous = replace(sample(), in_octets=2**64 - 101, out_octets=2**64 - 201)
    current = next_sample(
        previous,
        in_octets=2**64 - 1,
        out_octets=2**64 - 1,
    )

    rate = calculate_interface_traffic_rate(previous, current)

    assert rate is not None
    assert rate.in_bps == 80
    assert rate.out_bps == 160
