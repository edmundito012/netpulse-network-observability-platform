import asyncio
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.api.websocket import dashboard_manager
from app.core.config import settings
from app.core.correlation import (
    CorrelationConfiguration,
)
from app.core.device_state_cache import (
    get_all_device_states,
    update_device_state,
)
from app.core.logging import logger
from app.core.metrics import device_status_total
from app.db.session import (
    SessionLocal,
    engine,
)
from app.models.device import DeviceStatus
from app.models.device_event import DeviceEventType
from app.repositories.device_event_repository import DeviceEventRepository
from app.repositories.device_metric_repository import DeviceMetricRepository
from app.repositories.device_repository import DeviceRepository
from app.repositories.device_snmp_system_snapshot_repository import (
    DeviceSNMPSystemSnapshotRepository,
)
from app.services.alert_service import AlertService
from app.services.correlation_worker_lock_service import (
    CorrelationWorkerLockService,
)
from app.services.correlation_worker_service import (
    CorrelationWorkerService,
)
from app.services.dashboard_service import DashboardService
from app.services.device_availability_alert_service import (
    DeviceAvailabilityAlertService,
)
from app.services.device_status_confirmation_service import (
    DeviceStatusConfirmationService,
)
from app.services.flapping_alert_service import (
    FlappingAlertService,
)
from app.services.latency_alert_service import (
    LatencyAlertService,
)
from app.services.monitoring_service import MonitoringService
from app.services.monitoring_task_execution_service import run_monitored_task
from app.services.monitoring_task_result import MonitoringTaskResult
from app.services.snmp_interface_collection_service import (
    collect_snmp_interface_samples,
)
from app.services.snmp_service import SNMPService

scheduler = BackgroundScheduler()


def update_device_status_metrics():
    states = get_all_device_states()

    online_count = 0
    offline_count = 0
    unknown_count = 0

    for state in states.values():
        status = state.get("status")

        if status == DeviceStatus.ONLINE:
            online_count += 1
        elif status == DeviceStatus.OFFLINE:
            offline_count += 1
        else:
            unknown_count += 1

    device_status_total.labels(
        status="ONLINE",
    ).set(online_count)

    device_status_total.labels(
        status="OFFLINE",
    ).set(offline_count)

    device_status_total.labels(
        status="UNKNOWN",
    ).set(unknown_count)


async def ping_device_task(device):
    (
        status,
        response_time_ms,
        packet_loss_percent,
        jitter_ms,
    ) = await MonitoringService.ping_device_async(
        device.ip_address,
    )

    return {
        "device_id": device.id,
        "status": status,
        "response_time_ms": response_time_ms,
        "packet_loss_percent": packet_loss_percent,
        "jitter_ms": jitter_ms,
    }


async def monitor_devices_async() -> MonitoringTaskResult:
    db: Session = SessionLocal()

    try:
        devices = DeviceRepository.get_all(db)

        ping_results = await asyncio.gather(
            *[ping_device_task(device) for device in devices],
            return_exceptions=True,
        )

        results_by_device_id = {}

        for result in ping_results:
            if isinstance(result, Exception):
                logger.error("Ping task error: %s", result)
                continue

            results_by_device_id[result["device_id"]] = result

        for device in devices:
            result = results_by_device_id.get(device.id)

            if not result:
                continue

            previous_status = device.status
            observed_status = result["status"]

            DeviceMetricRepository.create(
                db=db,
                device_id=device.id,
                status=observed_status,
                response_time_ms=result["response_time_ms"],
                packet_loss_percent=result["packet_loss_percent"],
                jitter_ms=result["jitter_ms"],
            )

            status = DeviceStatusConfirmationService.confirm(
                db=db,
                device_id=device.id,
                current_status=previous_status,
                observed_status=observed_status,
            )

            device.status = status

            update_device_state(
                device.id,
                {
                    "device_id": device.id,
                    "device_name": device.name,
                    "ip_address": device.ip_address,
                    "status": status,
                    "response_time_ms": result["response_time_ms"],
                    "packet_loss_percent": result["packet_loss_percent"],
                    "jitter_ms": result["jitter_ms"],
                    "last_checked_at": datetime.now(UTC).isoformat(),
                },
            )

            if (
                status == DeviceStatus.OFFLINE
                and previous_status != DeviceStatus.OFFLINE
            ):
                DeviceEventRepository.create(
                    db=db,
                    device_id=device.id,
                    event_type=DeviceEventType.DEVICE_OFFLINE,
                    message=f"Device {device.name} changed status to OFFLINE",
                )

                logger.warning(
                    "Device %s changed status to OFFLINE",
                    device.id,
                )

            if status == DeviceStatus.ONLINE and previous_status != DeviceStatus.ONLINE:
                DeviceEventRepository.create(
                    db=db,
                    device_id=device.id,
                    event_type=DeviceEventType.DEVICE_ONLINE,
                    message=f"Device {device.name} changed status to ONLINE",
                )

                logger.info(
                    "Device %s changed status to ONLINE",
                    device.id,
                )

            if observed_status == DeviceStatus.ONLINE and status == DeviceStatus.ONLINE:
                AlertService.create_packet_loss_alert_if_needed(
                    db=db,
                    device_id=device.id,
                    device_name=device.name,
                    packet_loss_percent=result["packet_loss_percent"],
                )

            LatencyAlertService.create_latency_trend_alert_if_needed(
                db=db,
                device_id=device.id,
                device_name=device.name,
            )

            FlappingAlertService.create_flapping_alert_if_needed(
                db=db,
                device_id=device.id,
                device_name=device.name,
            )

            DeviceAvailabilityAlertService.reconcile(
                db=db,
                device_id=device.id,
                device_name=device.name,
                status=status,
            )

        db.commit()

        update_device_status_metrics()

        logger.info("Async device monitoring cycle completed")
        succeeded = sum(device.id in results_by_device_id for device in devices)
        return MonitoringTaskResult(
            attempted=len(devices),
            succeeded=succeeded,
            failed=len(devices) - succeeded,
        )

    except Exception as e:
        db.rollback()
        logger.error("Async monitoring error: %s", e)
        raise

    finally:
        db.close()


def monitor_devices() -> MonitoringTaskResult:
    return run_monitored_task(
        "monitor_devices",
        lambda: asyncio.run(monitor_devices_async()),
    )


async def collect_snmp_for_device(device):
    try:
        system_info = await SNMPService.get_system_info(
            ip_address=device.ip_address,
            port=device.snmp_port,
        )

        return {
            "device_id": device.id,
            "success": True,
            "system_info": system_info,
        }

    except Exception as e:
        return {
            "device_id": device.id,
            "success": False,
            "error": str(e),
        }


async def collect_snmp_system_snapshots_async() -> MonitoringTaskResult:
    db: Session = SessionLocal()

    try:
        devices = [
            device for device in DeviceRepository.get_all(db) if device.snmp_enabled
        ]

        snmp_results = await asyncio.gather(
            *[collect_snmp_for_device(device) for device in devices],
            return_exceptions=True,
        )

        devices_by_id = {device.id: device for device in devices}
        succeeded = 0

        for result in snmp_results:
            if isinstance(result, Exception):
                logger.error("SNMP task error: %s", result)
                continue

            device = devices_by_id.get(result["device_id"])

            if not device:
                continue

            if not result["success"]:
                logger.info(
                    "SNMP unavailable for device %s: %s",
                    device.id,
                    result["error"],
                )
                continue

            system_info = result["system_info"]

            DeviceSNMPSystemSnapshotRepository.create(
                db=db,
                device_id=device.id,
                sysdescr=system_info.get("sysdescr"),
                sysuptime=system_info.get("sysuptime"),
                syscontact=system_info.get("syscontact"),
                sysname=system_info.get("sysname"),
                syslocation=system_info.get("syslocation"),
            )

            DeviceEventRepository.create(
                db=db,
                device_id=device.id,
                event_type=DeviceEventType.SNMP_SNAPSHOT_COLLECTED,
                message=(f"SNMP system snapshot collected for device {device.name}"),
            )

            succeeded += 1

            logger.info(
                "SNMP snapshot collected for device %s",
                device.id,
            )

        db.commit()

        logger.info("Async SNMP snapshot cycle completed")
        return MonitoringTaskResult(
            attempted=len(devices),
            succeeded=succeeded,
            failed=len(devices) - succeeded,
        )

    except Exception as e:
        db.rollback()
        logger.error("SNMP scheduler error: %s", e)
        raise

    finally:
        db.close()


def collect_snmp_system_snapshots() -> MonitoringTaskResult:
    return run_monitored_task(
        "collect_snmp_system_snapshots",
        lambda: asyncio.run(collect_snmp_system_snapshots_async()),
    )


def tracked_collect_snmp_interface_samples() -> MonitoringTaskResult:
    return run_monitored_task(
        "collect_snmp_interface_samples",
        collect_snmp_interface_samples,
    )


async def broadcast_dashboard_overview():
    db: Session = SessionLocal()

    try:
        overview = DashboardService.refresh_dashboard_cache(db=db)

        await dashboard_manager.broadcast(overview)

    except Exception as e:
        logger.error("Dashboard broadcast error: %s", e)

    finally:
        db.close()


def broadcast_dashboard_overview_job():
    asyncio.run(broadcast_dashboard_overview())


def warm_up_caches():
    db: Session = SessionLocal()

    try:
        DashboardService.refresh_dashboard_cache(db=db)
        logger.info("Dashboard cache warmed up")

    except Exception as e:
        logger.error("Cache warm-up error: %s", e)

    finally:
        db.close()


def run_correlation_worker():
    """Process alerts awaiting automatic correlation."""

    if not settings.CORRELATION_WORKER_ENABLED:
        logger.debug("Correlation worker is disabled")
        return

    with engine.connect() as connection:
        with CorrelationWorkerLockService.acquire(
            connection,
        ) as acquired:
            if not acquired:
                logger.info("Correlation worker skipped (lock already acquired)")
                return

            db: Session = SessionLocal(
                bind=connection,
            )

            try:
                configuration = CorrelationConfiguration(
                    window_seconds=(settings.CORRELATION_WINDOW_SECONDS),
                    threshold=(settings.CORRELATION_THRESHOLD),
                    max_candidates=(settings.CORRELATION_MAX_CANDIDATES),
                )

                result = CorrelationWorkerService.run_batch(
                    db=db,
                    batch_size=(settings.CORRELATION_WORKER_BATCH_SIZE),
                    configuration=configuration,
                )

                logger.info(
                    "Correlation worker cycle completed: "
                    "discovered=%s processed=%s "
                    "applied=%s replayed=%s failed=%s",
                    result.discovered,
                    result.processed,
                    result.applied,
                    result.replayed,
                    result.failed,
                )

            except Exception:
                db.rollback()

                logger.exception("Correlation worker cycle failed")

            finally:
                db.close()


def start_scheduler():
    if scheduler.running:
        logger.info("Monitoring scheduler already running")
        return

    scheduler.add_job(
        monitor_devices,
        "interval",
        seconds=settings.MONITOR_INTERVAL_SECONDS,
        id="monitor_devices",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    scheduler.add_job(
        tracked_collect_snmp_interface_samples,
        "interval",
        seconds=settings.SNMP_INTERVAL_SECONDS,
        id="collect_snmp_interface_samples",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    scheduler.add_job(
        collect_snmp_system_snapshots,
        "interval",
        seconds=settings.SNMP_INTERVAL_SECONDS,
        id="collect_snmp_system_snapshots",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    if settings.CORRELATION_WORKER_ENABLED:
        scheduler.add_job(
            run_correlation_worker,
            "interval",
            seconds=(settings.CORRELATION_WORKER_INTERVAL_SECONDS),
            id="correlation_worker",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    scheduler.start()

    logger.info(
        "Monitoring scheduler started with intervals: monitor=%ss snmp=%ss",
        settings.MONITOR_INTERVAL_SECONDS,
        settings.SNMP_INTERVAL_SECONDS,
    )


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=True)
        logger.info("Monitoring scheduler stopped")
