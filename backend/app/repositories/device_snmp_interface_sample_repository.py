"""Persistence of one complete interface collection."""

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.device_snmp_interface_sample import DeviceSNMPInterfaceSample


class DeviceSNMPInterfaceSampleRepository:
    @staticmethod
    def add_collection(
        db: Session,
        device_id: int,
        interfaces: list[dict],
        collected_at: datetime,
    ) -> list[DeviceSNMPInterfaceSample]:
        samples = [
            DeviceSNMPInterfaceSample(
                device_id=device_id,
                collected_at=collected_at,
                **interface,
            )
            for interface in interfaces
        ]
        db.add_all(samples)
        db.flush()
        return samples
