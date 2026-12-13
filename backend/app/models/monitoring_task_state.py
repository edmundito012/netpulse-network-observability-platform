"""Persistent latest execution state for each monitoring task."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class MonitoringTaskState(Base):
    __tablename__ = "monitoring_task_states"

    __table_args__ = (
        CheckConstraint(
            "status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED', 'EMPTY')",
            name="ck_monitoring_task_status",
        ),
        CheckConstraint(
            "attempted_count >= 0 AND succeeded_count >= 0 AND failed_count >= 0",
            name="ck_monitoring_task_counts",
        ),
        CheckConstraint(
            "succeeded_count + failed_count <= attempted_count",
            name="ck_monitoring_task_count_total",
        ),
        CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="ck_monitoring_task_duration",
        ),
        CheckConstraint(
            "consecutive_failures >= 0",
            name="ck_monitoring_task_failures",
        ),
    )

    task_name: Mapped[str] = mapped_column(String(80), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    attempted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    succeeded_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    consecutive_failures: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
