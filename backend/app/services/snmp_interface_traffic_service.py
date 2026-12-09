"""Calculate traffic rates from compatible SNMP counter samples."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class InterfaceCounterSample:
    device_id: int
    interface_index: int
    name: str
    collected_at: datetime
    in_octets: int
    out_octets: int
    agent_uptime_ticks: int | None
    discontinuity_ticks: int | None


@dataclass(frozen=True)
class InterfaceTrafficRate:
    in_bps: Decimal
    out_bps: Decimal


def calculate_interface_traffic_rate(
    previous: InterfaceCounterSample | None,
    current: InterfaceCounterSample,
) -> InterfaceTrafficRate | None:
    if previous is None:
        return None

    if (
        previous.device_id,
        previous.interface_index,
        previous.name,
    ) != (
        current.device_id,
        current.interface_index,
        current.name,
    ):
        return None

    for sample in (previous, current):
        if (
            sample.collected_at.tzinfo is None
            or sample.collected_at.utcoffset() is None
        ):
            return None
        if not all(
            0 <= counter <= 2**64 - 1
            for counter in (sample.in_octets, sample.out_octets)
        ):
            return None
        if sample.agent_uptime_ticks is None or sample.discontinuity_ticks is None:
            return None
        if not (0 <= sample.discontinuity_ticks <= sample.agent_uptime_ticks < 2**32):
            return None

    if current.agent_uptime_ticks <= previous.agent_uptime_ticks:
        return None
    if current.discontinuity_ticks != previous.discontinuity_ticks:
        return None

    elapsed = current.collected_at - previous.collected_at
    elapsed_microseconds = (
        elapsed.days * 86_400_000_000
        + elapsed.seconds * 1_000_000
        + elapsed.microseconds
    )
    if elapsed_microseconds <= 0:
        return None

    incoming = current.in_octets - previous.in_octets
    outgoing = current.out_octets - previous.out_octets
    if incoming < 0 or outgoing < 0:
        return None

    seconds = Decimal(elapsed_microseconds) / Decimal(1_000_000)
    return InterfaceTrafficRate(
        in_bps=Decimal(incoming) * 8 / seconds,
        out_bps=Decimal(outgoing) * 8 / seconds,
    )
