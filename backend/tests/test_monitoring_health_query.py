"""Verify monitoring health against persisted PostgreSQL task states."""

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models.monitoring_task_state import MonitoringTaskState
from app.repositories.monitoring_task_state_repository import (
    MonitoringTaskStateRepository as Repository,
)
from app.services import monitoring_health_service as module


@pytest.fixture
def database(monkeypatch):
    if engine.url.database != "netpulse_test":
        pytest.fail("These tests require the netpulse_test database")

    with engine.connect() as connection:
        transaction = connection.begin()
        db = Session(bind=connection, join_transaction_mode="create_savepoint")
        name = f"test-{uuid4()}"
        monkeypatch.setattr(module, "expected_task_intervals", lambda: {name: 30})
        try:
            yield db, name
        finally:
            db.close()
            transaction.rollback()


@pytest.mark.parametrize(
    ("attempted", "succeeded", "failed", "health"),
    [
        (2, 2, 0, "healthy"),
        (2, 1, 1, "partial"),
        (2, 0, 2, "failed"),
        (0, 0, 0, "idle"),
    ],
)
def test_query_reads_committed_results(database, attempted, succeeded, failed, health):
    db, name = database
    run_id = Repository.begin(db, name)
    db.commit()
    assert Repository.finish(
        db,
        name,
        run_id,
        attempted=attempted,
        succeeded=succeeded,
        failed=failed,
        duration_seconds=0.1,
    )
    db.commit()
    db.expire_all()

    result = module.get_monitoring_health(db)

    assert result["checked_at"].tzinfo is not None
    task = result["tasks"][0]
    assert task["task_name"] == name
    assert task["health"] == health
    assert task["attempted_count"] == attempted
    assert task["succeeded_count"] == succeeded
    assert task["failed_count"] == failed
    assert task["age_seconds"] >= 0


def test_query_reports_missing_execution(database):
    db, _ = database

    result = module.get_monitoring_health(db)

    assert result["status"] == "degraded"
    assert result["tasks"][0]["health"] == "never_run"


def test_query_detects_persisted_stuck_execution(database):
    db, name = database
    Repository.begin(db, name)
    db.commit()
    state = db.get(MonitoringTaskState, name)
    database_now = db.scalar(select(func.clock_timestamp()))
    state.started_at = database_now - timedelta(seconds=120)
    db.commit()

    result = module.get_monitoring_health(db)

    assert result["status"] == "degraded"
    assert result["tasks"][0]["health"] == "stuck"
