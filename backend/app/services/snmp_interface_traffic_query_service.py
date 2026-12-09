"""Query latest interface rates without modifying stored counters."""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy.orm import Session

from app.repositories.device_snmp_interface_sample_repository import (
    DeviceSNMPInterfaceSampleRepository,
)
from app.services.snmp_interface_traffic_service import (
    InterfaceCounterSample,
    calculate_interface_traffic_rate,
)


def get_latest_interface_traffic(db: Session, device_id: int) -> list[dict]:
    samples = DeviceSNMPInterfaceSampleRepository.get_latest_pairs_by_device(
        db, device_id
    )
    grouped = defaultdict(list)
    for sample in samples:
        grouped[sample.interface_index].append(sample)

    def convert(sample):
        return InterfaceCounterSample(
            device_id=sample.device_id,
            interface_index=sample.interface_index,
            name=sample.name,
            collected_at=sample.collected_at,
            in_octets=int(sample.in_octets),
            out_octets=int(sample.out_octets),
            agent_uptime_ticks=(
                int(sample.agent_uptime_ticks)
                if sample.agent_uptime_ticks is not None
                else None
            ),
            discontinuity_ticks=(
                int(sample.discontinuity_ticks)
                if sample.discontinuity_ticks is not None
                else None
            ),
        )

    result = []
    for interface_index, pair in sorted(grouped.items()):
        current = pair[0]
        previous = convert(pair[1]) if len(pair) > 1 else None
        rate = calculate_interface_traffic_rate(previous, convert(current))
        result.append(
            {
                "device_id": device_id,
                "interface_index": interface_index,
                "name": current.name,
                "oper_status": current.oper_status,
                "collected_at": current.collected_at,
                "in_bps": rate.in_bps if rate else None,
                "out_bps": rate.out_bps if rate else None,
                "in_mbps": rate.in_bps / Decimal(1_000_000) if rate else None,
                "out_mbps": rate.out_bps / Decimal(1_000_000) if rate else None,
            }
        )
    return result
