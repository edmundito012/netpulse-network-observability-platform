from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.db.session import get_db
from app.models.user import User, UserRole
from app.repositories.device_event_repository import DeviceEventRepository
from app.repositories.device_metric_repository import (
    DeviceMetricRepository,
)
from app.repositories.device_repository import (
    DeviceRepository,
)
from app.repositories.device_snmp_system_snapshot_repository import (
    DeviceSNMPSystemSnapshotRepository,
)
from app.schemas.device import (
    DeviceCreate,
    DeviceRead,
    DeviceUpdate,
)
from app.schemas.device_event import DeviceEventRead
from app.schemas.device_interface_traffic import DeviceInterfaceTrafficRead
from app.schemas.device_metric import DeviceMetricRead
from app.schemas.device_snmp_system_snapshot import (
    DeviceSNMPSystemSnapshotRead,
)
from app.schemas.device_summary import DeviceSummaryRead
from app.schemas.failure_risk import FailureRiskRead
from app.schemas.health_score import HealthScoreRead
from app.schemas.pagination import PaginatedResponse
from app.schemas.top_risk_device import (
    TopRiskDeviceRead,
)
from app.services.audit_log_service import AuditLogService
from app.services.device_service import DeviceService
from app.services.device_summary_service import DeviceSummaryService
from app.services.failure_risk_service import FailureRiskService
from app.services.health_score_service import HealthScoreService
from app.services.risk_service import (
    RiskService,
)
from app.services.snmp_interface_traffic_query_service import (
    get_latest_interface_traffic,
)
from app.services.snmp_service import SNMPService

router = APIRouter(prefix="/devices", tags=["Devices"])


@router.get("/", response_model=list[DeviceRead])
def list_devices(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER)
    ),
):
    return DeviceService.get_devices(db)


@router.get(
    "/{device_id}/health-score",
    response_model=HealthScoreRead,
)
def get_device_health_score(
    device_id: int,
    db: Session = Depends(get_db),
):
    device = DeviceService.get_device(
        db=db,
        device_id=device_id,
    )

    return HealthScoreService.calculate(
        db=db,
        device=device,
    )


@router.get(
    "/{device_id}/failure-risk",
    response_model=FailureRiskRead,
)
def get_device_failure_risk(
    device_id: int,
    db: Session = Depends(get_db),
):
    device = DeviceService.get_device(
        db=db,
        device_id=device_id,
    )

    return FailureRiskService.calculate(
        db=db,
        device=device,
    )


@router.get(
    "/risk/top",
    response_model=list[TopRiskDeviceRead],
)
def get_top_risk_devices(
    limit: int = 10,
    db: Session = Depends(get_db),
):
    return RiskService.get_top_risk_devices(
        db=db,
        limit=limit,
    )


@router.post("/", response_model=DeviceRead)
def create_device(
    device_data: DeviceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR)),
):
    try:
        created_device = DeviceService.create_device(
            db=db,
            device_data=device_data,
        )

        AuditLogService.log(
            db=db,
            user_id=current_user.id,
            action="CREATE_DEVICE",
            resource_type="DEVICE",
            resource_id=created_device.id,
            details={
                "name": created_device.name,
                "ip_address": created_device.ip_address,
            },
        )

        return created_device

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/{device_id}/ping", response_model=DeviceRead)
def ping_device(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR)),
):
    try:
        return DeviceService.ping_device(db=db, device_id=device_id)

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get(
    "/{device_id}/metrics",
    response_model=PaginatedResponse[DeviceMetricRead],
)
def get_device_metrics(
    device_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.OPERATOR,
            UserRole.VIEWER,
        )
    ),
):
    return DeviceMetricRepository.get_paginated_by_device_id(
        db=db,
        device_id=device_id,
        page=page,
        page_size=page_size,
    )


@router.get("/{device_id}/snmp/system")
async def get_device_snmp_system(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.OPERATOR,
            UserRole.VIEWER,
        )
    ),
):
    device = DeviceRepository.get_by_id(db, device_id)

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    if not device.snmp_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="SNMP is disabled for this device",
        )

    try:
        system_info = await SNMPService.get_system_info(
            ip_address=device.ip_address,
            port=device.snmp_port,
        )

        return {
            "device_id": device.id,
            "ip_address": device.ip_address,
            **system_info,
        }

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"SNMP error: {str(e)}",
        ) from e


@router.get(
    "/{device_id}/snmp/system/snapshots",
    response_model=PaginatedResponse[DeviceSNMPSystemSnapshotRead],
)
def get_device_snmp_system_snapshots(
    device_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.OPERATOR,
            UserRole.VIEWER,
        )
    ),
):
    device = DeviceRepository.get_by_id(db, device_id)

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    return DeviceSNMPSystemSnapshotRepository.get_paginated_by_device_id(
        db=db,
        device_id=device.id,
        page=page,
        page_size=page_size,
    )


@router.post("/{device_id}/snmp/system/snapshot")
async def create_device_snmp_system_snapshot(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.OPERATOR,
        )
    ),
):
    device = DeviceRepository.get_by_id(db, device_id)

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    if not device.snmp_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="SNMP is disabled for this device",
        )

    try:
        system_info = await SNMPService.get_system_info(
            ip_address=device.ip_address,
            port=device.snmp_port,
        )

        snapshot = DeviceSNMPSystemSnapshotRepository.create(
            db=db,
            device_id=device.id,
            sysdescr=system_info.get("sysdescr"),
            sysuptime=system_info.get("sysuptime"),
            syscontact=system_info.get("syscontact"),
            sysname=system_info.get("sysname"),
            syslocation=system_info.get("syslocation"),
        )

        return snapshot

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"SNMP error: {str(e)}",
        ) from e


@router.get("/{device_id}/snmp/sysdescr")
async def get_device_sysdescr(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER)
    ),
):
    try:
        device = DeviceService.get_device(db=db, device_id=device_id)

        if not device.snmp_enabled:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="SNMP is disabled for this device",
            )

        sysdescr = await SNMPService.get_sysdescr(
            ip_address=device.ip_address,
            port=device.snmp_port,
        )

        return {
            "device_id": device.id,
            "ip_address": device.ip_address,
            "sysdescr": sysdescr,
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/{device_id}/summary", response_model=DeviceSummaryRead)
def get_device_summary(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.OPERATOR,
            UserRole.VIEWER,
        )
    ),
):
    summary = DeviceSummaryService.get_summary(
        db=db,
        device_id=device_id,
    )

    if not summary:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    return summary


@router.get(
    "/{device_id}/events",
    response_model=PaginatedResponse[DeviceEventRead],
)
def get_device_events(
    device_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.OPERATOR,
            UserRole.VIEWER,
        )
    ),
):
    return DeviceEventRepository.get_paginated(
        db=db,
        device_id=device_id,
        page=page,
        page_size=page_size,
    )


@router.get("/{device_id}", response_model=DeviceRead)
def get_device(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER)
    ),
):
    try:
        return DeviceService.get_device(db=db, device_id=device_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.put("/{device_id}", response_model=DeviceRead)
def update_device(
    device_id: int,
    device_data: DeviceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR)),
):
    try:
        updated_device = DeviceService.update_device(
            db=db,
            device_id=device_id,
            device_data=device_data,
        )

        AuditLogService.log(
            db=db,
            user_id=current_user.id,
            action="UPDATE_DEVICE",
            resource_type="DEVICE",
            resource_id=updated_device.id,
            details={
                "name": updated_device.name,
                "ip_address": updated_device.ip_address,
            },
        )

        return updated_device

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.delete("/{device_id}")
def delete_device(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    try:
        device = DeviceService.get_device(
            db=db,
            device_id=device_id,
        )

        DeviceService.delete_device(db=db, device_id=device_id)

        AuditLogService.log(
            db=db,
            user_id=current_user.id,
            action="DELETE_DEVICE",
            resource_type="DEVICE",
            resource_id=device_id,
            details={
                "name": device.name,
                "ip_address": device.ip_address,
            },
        )

        return {"message": "Device deleted successfully"}

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get(
    "/{device_id}/interfaces/traffic",
    response_model=list[DeviceInterfaceTrafficRead],
)
def get_device_interface_traffic(
    device_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER)
    ),
):
    device = DeviceRepository.get_by_id(db, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    rows = get_latest_interface_traffic(db, device_id)
    now = datetime.now(UTC)
    stale_after_seconds = max(1, settings.SNMP_INTERVAL_SECONDS * 3)

    result = []
    for row in rows:
        elapsed = (now - row["collected_at"]).total_seconds()
        result.append(
            {
                **row,
                "age_seconds": max(0.0, elapsed),
                "is_stale": elapsed > stale_after_seconds,
                "timestamp_in_future": elapsed < 0,
            }
        )
    return result
