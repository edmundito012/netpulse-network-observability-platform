"""Persist monitoring task execution independently of collection transactions."""

from collections.abc import Callable
from time import monotonic

from app.db.session import SessionLocal
from app.repositories.monitoring_task_state_repository import (
    MonitoringTaskStateRepository,
)
from app.services.monitoring_task_result import MonitoringTaskResult


def run_monitored_task(
    task_name: str,
    task: Callable[[], MonitoringTaskResult],
) -> MonitoringTaskResult:
    with SessionLocal() as db:
        run_id = MonitoringTaskStateRepository.begin(db, task_name)
        db.commit()

    started = monotonic()

    def finish(result: MonitoringTaskResult, *, fatal: bool = False) -> None:
        with SessionLocal() as db:
            updated = MonitoringTaskStateRepository.finish(
                db,
                task_name,
                run_id,
                attempted=result.attempted,
                succeeded=result.succeeded,
                failed=result.failed,
                duration_seconds=monotonic() - started,
                fatal=fatal,
            )
            if not updated:
                raise RuntimeError(
                    f"Monitoring execution is no longer current: {task_name}"
                )
            db.commit()

    try:
        result = task()
        if not isinstance(result, MonitoringTaskResult):
            raise TypeError("Monitoring task must return MonitoringTaskResult")
    except Exception:
        finish(MonitoringTaskResult(), fatal=True)
        raise

    finish(result)
    return result
