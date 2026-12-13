"""Periodic interface collection with isolated device transactions."""

import asyncio
from datetime import UTC, datetime

from app.core.logging import logger
from app.db.session import SessionLocal
from app.repositories.device_repository import DeviceRepository
from app.repositories.device_snmp_interface_sample_repository import (
    DeviceSNMPInterfaceSampleRepository,
)
from app.services.monitoring_task_result import MonitoringTaskResult
from app.services.snmp_interface_service import SNMPInterfaceService


async def collect_snmp_interface_samples_async() -> MonitoringTaskResult:
    with SessionLocal() as db:
        devices = [
            (device.id, str(device.ip_address), device.snmp_port)
            for device in DeviceRepository.get_all(db)
            if device.snmp_enabled
        ]

    semaphore = asyncio.Semaphore(8)

    async def collect(device_id: int, ip_address: str, port: int | None) -> bool:
        async with semaphore:
            try:
                interfaces = await SNMPInterfaceService.get_interfaces(
                    ip_address, port=port
                )
                if not interfaces:
                    logger.info(
                        "SNMP interface collection returned no samples for device %s",
                        device_id,
                    )
                    return False

                collected_at = datetime.now(UTC)
                with SessionLocal() as db:
                    DeviceSNMPInterfaceSampleRepository.add_collection(
                        db=db,
                        device_id=device_id,
                        interfaces=interfaces,
                        collected_at=collected_at,
                    )
                    db.commit()

                logger.info(
                    "SNMP interface samples collected for device %s: %s",
                    device_id,
                    len(interfaces),
                )
                return True
            except Exception as error:
                logger.info(
                    "SNMP interface collection unavailable for device %s: %s",
                    device_id,
                    error,
                )
                return False

    results = await asyncio.gather(
        *(collect(device_id, address, port) for device_id, address, port in devices)
    )
    succeeded = sum(results)
    return MonitoringTaskResult(
        attempted=len(devices),
        succeeded=succeeded,
        failed=len(devices) - succeeded,
    )


def collect_snmp_interface_samples() -> MonitoringTaskResult:
    return asyncio.run(collect_snmp_interface_samples_async())
