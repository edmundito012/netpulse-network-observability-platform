"""PostgreSQL execution-state tests isolated by an outer transaction."""

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models.monitoring_task_state import MonitoringTaskState
from app.repositories.monitoring_task_state_repository import (
    MonitoringTaskStateRepository as Repository,
)


@pytest.fixture
def db():
    if engine.url.database != "netpulse_test":
        pytest.fail("These integration tests require netpulse_test")
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(
            bind=connection, join_transaction_mode="create_savepoint"
        ) as session:
            yield session
        transaction.rollback()


def read(db, name):
    db.expire_all()
    return db.scalar(
        select(MonitoringTaskState).where(MonitoringTaskState.task_name == name)
    )


def finish(db, name, run_id, **changes):
    values = {
        "attempted": 2,
        "succeeded": 2,
        "failed": 0,
        "duration_seconds": 1.5,
    }
    values.update(changes)
    return Repository.finish(db, name, run_id, **values)


def test_success_persists_across_commit(db):
    name = f"test-{uuid4()}"
    run_id = Repository.begin(db, name)
    db.commit()

    assert read(db, name).status == "RUNNING"
    assert finish(db, name, run_id)
    db.commit()

    row = read(db, name)
    assert row.status == "SUCCESS"
    assert row.last_success_at is not None
    assert row.finished_at >= row.started_at
    assert row.duration_seconds == 1.5
    assert row.succeeded_count == 2


def test_partial_failure_and_empty_preserve_last_success(db):
    name = f"test-{uuid4()}"
    assert finish(db, name, Repository.begin(db, name))
    success_at = read(db, name).last_success_at

    for changes, expected in [
        ({"succeeded": 1, "failed": 1}, "PARTIAL"),
        ({"succeeded": 0, "failed": 2}, "FAILED"),
        ({"attempted": 0, "succeeded": 0}, "EMPTY"),
    ]:
        run_id = Repository.begin(db, name)
        assert finish(db, name, run_id, **changes)
        row = read(db, name)
        assert row.status == expected
        assert row.last_success_at == success_at


def test_stale_and_duplicate_completions_are_ignored(db):
    name = f"test-{uuid4()}"
    old_run = Repository.begin(db, name)
    current_run = Repository.begin(db, name)

    assert not finish(db, name, old_run)
    assert read(db, name).status == "RUNNING"
    assert finish(db, name, current_run)
    assert not finish(db, name, current_run)
    assert read(db, name).run_id == current_run


def test_consecutive_fatal_failures_and_recovery(db):
    name = f"test-{uuid4()}"
    for expected in (1, 2):
        run_id = Repository.begin(db, name)
        assert finish(db, name, run_id, fatal=True)
        assert read(db, name).consecutive_failures == expected

    assert finish(db, name, Repository.begin(db, name))
    assert read(db, name).consecutive_failures == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"succeeded": 3},
        {"failed": -1},
        {"attempted": True},
        {"duration_seconds": -1},
        {"duration_seconds": float("nan")},
        {"duration_seconds": float("inf")},
    ],
)
def test_invalid_results_are_rejected(db, changes):
    name = f"test-{uuid4()}"
    run_id = Repository.begin(db, name)

    with pytest.raises(ValueError):
        finish(db, name, run_id, **changes)

    assert read(db, name).status == "RUNNING"
