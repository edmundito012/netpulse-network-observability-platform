"""Evaluate persisted collection health independently of API readiness."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.monitoring_task_state import MonitoringTaskState


def expected_task_intervals() -> dict[str, int]:
    return {
        "monitor_devices": settings.MONITOR_INTERVAL_SECONDS,
        "collect_snmp_system_snapshots": settings.SNMP_INTERVAL_SECONDS,
        "collect_snmp_interface_samples": settings.SNMP_INTERVAL_SECONDS,
    }


def evaluate_monitoring_health(
    states: list[MonitoringTaskState],
    now: datetime,
    intervals: dict[str, int],
) -> dict:
    by_name = {state.task_name: state for state in states}
    tasks = []

    for name, interval in intervals.items():
        state = by_name.get(name)
        threshold = interval * 3
        task = {
            "task_name": name,
            "interval_seconds": interval,
            "stale_after_seconds": threshold,
            "status": state.status if state else "NEVER_RUN",
            "health": "never_run",
            "started_at": state.started_at if state else None,
            "finished_at": state.finished_at if state else None,
            "last_success_at": state.last_success_at if state else None,
            "age_seconds": None,
            "duration_seconds": state.duration_seconds if state else None,
            "attempted_count": state.attempted_count if state else 0,
            "succeeded_count": state.succeeded_count if state else 0,
            "failed_count": state.failed_count if state else 0,
            "consecutive_failures": state.consecutive_failures if state else 0,
        }

        if state is not None:
            age = (now - state.started_at).total_seconds()
            task["age_seconds"] = max(0.0, age)
            timestamps = (
                state.started_at,
                state.finished_at,
                state.last_success_at,
            )

            if any(value is not None and value > now for value in timestamps):
                task["health"] = "clock_error"
            elif age > threshold:
                task["health"] = "stuck" if state.status == "RUNNING" else "stale"
            else:
                task["health"] = {
                    "RUNNING": "running",
                    "SUCCESS": "healthy",
                    "PARTIAL": "partial",
                    "FAILED": "failed",
                    "EMPTY": "idle",
                }.get(state.status, "invalid")

        tasks.append(task)

    acceptable = {"healthy", "running", "idle"}
    if not tasks or any(task["health"] not in acceptable for task in tasks):
        status = "degraded"
    elif any(task["health"] == "running" for task in tasks):
        status = "running"
    elif all(task["health"] == "idle" for task in tasks):
        status = "idle"
    else:
        status = "healthy"

    return {"status": status, "checked_at": now, "tasks": tasks}


def get_monitoring_health(db: Session) -> dict:
    intervals = expected_task_intervals()
    states = list(
        db.scalars(
            select(MonitoringTaskState).where(
                MonitoringTaskState.task_name.in_(intervals)
            )
        )
    )
    now = db.scalar(select(func.clock_timestamp()))
    return evaluate_monitoring_health(states, now, intervals)
