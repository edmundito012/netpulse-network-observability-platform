"""Retrieve one bounded device series for current experience scoring."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.analytics import SortDirection
from app.core.config import settings
from app.repositories.device_metric_repository import DeviceMetricRepository
from app.services.score_data_quality_service import (
    ScoreDataWindow,
    evaluate_score_window,
)


def get_score_data_window(
    db: Session,
    *,
    device_id: int | None = None,
) -> ScoreDataWindow:
    if device_id is not None and (type(device_id) is not int or device_id < 1):
        raise ValueError("device_id must be a positive integer")

    selected_device_id = (
        device_id
        if device_id is not None
        else DeviceMetricRepository.get_latest_device_id(db)
    )
    samples = (
        DeviceMetricRepository.get_window(
            db,
            device_id=selected_device_id,
            limit=100,
            sort_direction=SortDirection.ASCENDING,
        )
        if selected_device_id is not None
        else []
    )

    # Read the clock after the samples to avoid a concurrent insert appearing
    # to be in the future merely because it followed the initial clock read.
    now = db.scalar(select(func.clock_timestamp()))
    result = evaluate_score_window(
        samples,
        device_id=selected_device_id,
        now=now,
        interval_seconds=settings.MONITOR_INTERVAL_SECONDS,
    )
    result.metadata["selection"] = (
        "explicit_device" if device_id is not None else "latest_metric_device"
    )
    result.metadata["sample_limit"] = 100
    return result
