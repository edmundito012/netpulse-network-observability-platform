"""Persistence of one complete interface collection."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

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

    @staticmethod
    def get_latest_pairs_by_device(
        db: Session,
        device_id: int,
    ) -> list[DeviceSNMPInterfaceSample]:
        model = DeviceSNMPInterfaceSample
        ranked = (
            select(
                model,
                func.row_number()
                .over(
                    partition_by=model.interface_index,
                    order_by=(model.collected_at.desc(), model.id.desc()),
                )
                .label("sample_rank"),
            )
            .where(model.device_id == device_id)
            .subquery()
        )
        sample = aliased(model, ranked)
        statement = (
            select(sample)
            .where(ranked.c.sample_rank <= 2)
            .order_by(
                sample.interface_index,
                sample.collected_at.desc(),
                sample.id.desc(),
            )
        )
        return list(db.scalars(statement))
