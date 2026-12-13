"""Atomic persistence of the latest monitoring execution."""

import math
from uuid import uuid4

from sqlalchemy import case, func, update
from sqlalchemy.dialects.postgresql import insert

from app.models.monitoring_task_state import MonitoringTaskState


class MonitoringTaskStateRepository:
    @staticmethod
    def begin(db, task_name: str) -> str:
        if not task_name or len(task_name) > 80:
            raise ValueError("Invalid monitoring task name")
        run_id = str(uuid4())
        values = {
            "task_name": task_name,
            "run_id": run_id,
            "status": "RUNNING",
            "started_at": func.clock_timestamp(),
            "finished_at": None,
            "duration_seconds": None,
            "attempted_count": 0,
            "succeeded_count": 0,
            "failed_count": 0,
        }
        statement = insert(MonitoringTaskState).values(
            **values,
            consecutive_failures=0,
        )
        db.execute(
            statement.on_conflict_do_update(
                index_elements=["task_name"],
                set_={
                    key: value for key, value in values.items() if key != "task_name"
                },
            )
        )
        return run_id

    @staticmethod
    def finish(
        db,
        task_name: str,
        run_id: str,
        *,
        attempted: int,
        succeeded: int,
        failed: int,
        duration_seconds: float,
        fatal: bool = False,
    ) -> bool:
        counts = (attempted, succeeded, failed)
        if any(type(value) is not int or value < 0 for value in counts):
            raise ValueError("Counts must be non-negative integers")
        if succeeded + failed != attempted:
            raise ValueError("Every attempted device must have an outcome")
        if not math.isfinite(duration_seconds) or duration_seconds < 0:
            raise ValueError("Invalid execution duration")

        if fatal:
            status = "FAILED"
        elif attempted == 0:
            status = "EMPTY"
        elif failed == 0:
            status = "SUCCESS"
        elif succeeded:
            status = "PARTIAL"
        else:
            status = "FAILED"

        values = {
            "status": status,
            "finished_at": func.clock_timestamp(),
            "duration_seconds": duration_seconds,
            "attempted_count": attempted,
            "succeeded_count": succeeded,
            "failed_count": failed,
            "consecutive_failures": case(
                (status == "FAILED", MonitoringTaskState.consecutive_failures + 1),
                else_=0,
            ),
        }
        if status == "SUCCESS":
            values["last_success_at"] = func.clock_timestamp()

        statement = (
            update(MonitoringTaskState)
            .where(
                MonitoringTaskState.task_name == task_name,
                MonitoringTaskState.run_id == run_id,
                MonitoringTaskState.status == "RUNNING",
            )
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        return db.execute(statement).rowcount == 1
