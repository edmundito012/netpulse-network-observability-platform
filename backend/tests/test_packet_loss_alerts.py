from ipaddress import IPv6Address
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.alert import AlertSeverity, AlertStatus
from app.models.device import Device, DeviceStatus
from app.services.alert_service import AlertService


@pytest.fixture
def packet_loss_device():
    with SessionLocal() as configured_session:
        engine = configured_session.get_bind()

    with engine.connect() as connection:
        transaction = connection.begin()
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        try:
            unique_id = uuid4()
            address = IPv6Address((0xFD << 120) | (unique_id.int & ((1 << 120) - 1)))
            device = Device(
                name=f"Packet Loss Test Device {unique_id.hex}",
                ip_address=str(address),
                hostname=f"packet-loss-{unique_id.hex}",
                device_type="router",
                location="test-lab",
                status=DeviceStatus.ONLINE,
            )
            db.add(device)
            db.commit()
            db.refresh(device)

            yield db, device.id, device.name
        finally:
            db.close()
            transaction.rollback()


def test_warning_packet_loss_alert_is_created(packet_loss_device):
    db, device_id, device_name = packet_loss_device

    alert = AlertService.create_packet_loss_alert_if_needed(
        db=db,
        device_id=device_id,
        device_name=device_name,
        packet_loss_percent=10.0,
    )

    assert alert is not None
    assert alert.severity == AlertSeverity.WARNING
    assert alert.status == AlertStatus.OPEN
    assert "Packet loss detected" in alert.message


def test_critical_packet_loss_alert_is_created(packet_loss_device):
    db, device_id, device_name = packet_loss_device

    alert = AlertService.create_packet_loss_alert_if_needed(
        db=db,
        device_id=device_id,
        device_name=device_name,
        packet_loss_percent=25.0,
    )

    assert alert is not None
    assert alert.severity == AlertSeverity.CRITICAL
    assert alert.status == AlertStatus.OPEN
    assert "Packet loss detected" in alert.message


def test_no_packet_loss_alert_below_threshold(packet_loss_device):
    db, device_id, device_name = packet_loss_device

    alert = AlertService.create_packet_loss_alert_if_needed(
        db=db,
        device_id=device_id,
        device_name=device_name,
        packet_loss_percent=2.0,
    )

    assert alert is None
