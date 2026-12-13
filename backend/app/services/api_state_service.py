"""Refresh process-local API state from persisted monitoring results."""

import asyncio
from datetime import UTC

from sqlalchemy import func, select

from app.api.websocket import dashboard_manager, device_state_manager
from app.core.config import settings
from app.core.device_state_cache import replace_device_states
from app.core.logging import logger
from app.core.metrics import device_status_total
from app.db.session import SessionLocal
from app.models.device import Device, DeviceStatus
from app.models.device_metric import DeviceMetric
from app.services.dashboard_service import DashboardService


def load_device_states(db) -> dict:
    """Read each device and its latest metric in one database statement."""
    latest_metric_id = (
        select(DeviceMetric.id)
        .where(DeviceMetric.device_id == Device.id)
        .order_by(DeviceMetric.checked_at.desc(), DeviceMetric.id.desc())
        .limit(1)
        .correlate(Device)
        .scalar_subquery()
    )
    statement = (
        select(Device, DeviceMetric)
        .outerjoin(DeviceMetric, DeviceMetric.id == latest_metric_id)
        .order_by(Device.id)
    )
    states = {}
    for device, metric in db.execute(statement):
        if metric is None:
            continue
        checked_at = metric.checked_at
        if checked_at.tzinfo is None:
            checked_at = checked_at.replace(tzinfo=UTC)
        states[device.id] = {
            "device_id": device.id,
            "device_name": device.name,
            "ip_address": device.ip_address,
            "status": device.status,
            "response_time_ms": metric.response_time_ms,
            "packet_loss_percent": metric.packet_loss_percent,
            "jitter_ms": metric.jitter_ms,
            "last_checked_at": checked_at.isoformat(),
        }
    return states


def refresh_api_state() -> tuple[dict, dict]:
    """Use a short-lived session owned by the refresh thread."""
    with SessionLocal() as db:
        overview = DashboardService.refresh_dashboard_cache(db=db)
        states = load_device_states(db)
        counts = dict(
            db.execute(
                select(Device.status, func.count()).group_by(Device.status)
            ).all()
        )

    replace_device_states(states)
    for status in DeviceStatus:
        device_status_total.labels(status=status.value).set(counts.get(status, 0))
    return overview, states


async def refresh_and_broadcast() -> None:
    """Run database work off-loop and send on the API event loop."""
    overview, states = await asyncio.to_thread(refresh_api_state)
    await dashboard_manager.broadcast(overview)
    await device_state_manager.broadcast(states)


async def api_state_loop(stop: asyncio.Event) -> None:
    """Refresh sequentially and finish active work before stopping."""
    while not stop.is_set():
        try:
            await refresh_and_broadcast()
        except Exception:
            logger.exception("API state refresh failed")
        try:
            await asyncio.wait_for(
                stop.wait(),
                timeout=max(1, settings.DASHBOARD_BROADCAST_INTERVAL_SECONDS),
            )
        except TimeoutError:
            pass
