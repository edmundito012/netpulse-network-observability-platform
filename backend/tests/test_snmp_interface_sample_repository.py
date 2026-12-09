from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.device import Device, DeviceStatus
from app.models.device_snmp_interface_sample import DeviceSNMPInterfaceSample
from app.repositories.device_snmp_interface_sample_repository import (
    DeviceSNMPInterfaceSampleRepository,
)


def test_latest_pairs_are_ordered_and_isolated_by_device():
    with SessionLocal() as configured:
        engine = configured.get_bind()

    with engine.connect() as connection:
        transaction = connection.begin()
        db = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            devices = []
            for _ in range(2):
                identifier = uuid4().hex
                device = Device(
                    name=f"interface-query-{identifier}",
                    ip_address=f"fd00:{identifier[:4]}:{identifier[4:8]}:"
                    f"{identifier[8:12]}:{identifier[12:16]}:"
                    f"{identifier[16:20]}:{identifier[20:24]}:{identifier[24:28]}",
                    device_type="SIMULATOR",
                    status=DeviceStatus.ONLINE,
                )
                db.add(device)
                devices.append(device)
            db.flush()

            timestamp = datetime(2026, 12, 9, tzinfo=UTC)

            def add(device, index, seconds, counter):
                row = DeviceSNMPInterfaceSample(
                    device_id=device.id,
                    interface_index=index,
                    name=f"eth{index}",
                    description="Test interface",
                    oper_status=1,
                    in_octets=counter,
                    out_octets=counter,
                    agent_uptime_ticks=10000,
                    discontinuity_ticks=0,
                    collected_at=timestamp + timedelta(seconds=seconds),
                )
                db.add(row)
                db.flush()
                return row

            add(devices[0], 2, 0, 100)
            previous = add(devices[0], 2, 10, 2**64 - 2)
            latest = add(devices[0], 2, 10, 2**64 - 1)
            other_interface = add(devices[0], 7, 5, 200)
            add(devices[1], 2, 20, 999)
            db.commit()

            rows = DeviceSNMPInterfaceSampleRepository.get_latest_pairs_by_device(
                db, devices[0].id
            )

            assert [row.id for row in rows] == [
                latest.id,
                previous.id,
                other_interface.id,
            ]
            assert int(rows[0].in_octets) == 2**64 - 1
            assert all(row.device_id == devices[0].id for row in rows)
            assert (
                DeviceSNMPInterfaceSampleRepository.get_latest_pairs_by_device(db, -1)
                == []
            )
        finally:
            db.close()
            transaction.rollback()
