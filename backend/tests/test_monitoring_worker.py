"""Standalone worker ownership and shutdown behavior."""

from threading import Event
from unittest.mock import Mock

import pytest

from app import worker
from app.services import scheduler_service


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = True
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)

    start = Mock()
    stop_scheduler = Mock()
    heartbeat = tmp_path / "heartbeat"

    monkeypatch.setattr(worker, "engine", engine)
    monkeypatch.setattr(worker, "start_scheduler", start)
    monkeypatch.setattr(worker, "stop_scheduler", stop_scheduler)
    monkeypatch.setattr(worker, "scheduler", Mock(running=True))
    monkeypatch.setattr(worker, "HEARTBEAT_PATH", heartbeat)

    return connection, start, stop_scheduler, heartbeat


def test_worker_rejects_second_owner(runtime):
    connection, start, stop_scheduler, heartbeat = runtime
    connection.execute.return_value.scalar_one.return_value = False

    with pytest.raises(RuntimeError, match="Another monitoring worker"):
        worker.run_worker(Event())

    start.assert_not_called()
    stop_scheduler.assert_not_called()
    assert not heartbeat.exists()


def test_worker_finishes_jobs_before_releasing_lock(runtime):
    connection, start, stop_scheduler, heartbeat = runtime
    stop = Event()
    stop.set()
    events = []
    stop_scheduler.side_effect = lambda: events.append("jobs_stopped")

    def execute(statement, *args):
        if "pg_advisory_unlock" in str(statement):
            events.append("unlocked")
        return Mock(scalar_one=Mock(return_value=True))

    connection.execute.side_effect = execute

    worker.run_worker(stop)

    start.assert_called_once_with()
    assert events == ["jobs_stopped", "unlocked"]
    assert not heartbeat.exists()


def test_worker_connection_failure_stops_scheduler(runtime):
    connection, start, stop_scheduler, heartbeat = runtime
    connection.execute.side_effect = [
        Mock(scalar_one=Mock(return_value=True)),
        RuntimeError("Connection lost"),
        Mock(),
    ]

    with pytest.raises(RuntimeError, match="Connection lost"):
        worker.run_worker(Event())

    start.assert_called_once_with()
    stop_scheduler.assert_called_once_with()
    assert not heartbeat.exists()


def test_worker_invalidates_connection_if_unlock_fails(runtime):
    connection, start, stop_scheduler, heartbeat = runtime
    stop = Event()
    stop.set()
    connection.execute.side_effect = [
        Mock(scalar_one=Mock(return_value=True)),
        RuntimeError("Unlock failed"),
    ]

    worker.run_worker(stop)

    connection.invalidate.assert_called_once_with()
    stop_scheduler.assert_called_once_with()


def test_worker_detects_stopped_scheduler(runtime, monkeypatch):
    connection, start, stop_scheduler, heartbeat = runtime
    monkeypatch.setattr(worker, "scheduler", Mock(running=False))

    with pytest.raises(RuntimeError, match="stopped unexpectedly"):
        worker.run_worker(Event())

    stop_scheduler.assert_called_once_with()
    assert not heartbeat.exists()


def test_scheduler_registers_only_worker_jobs(monkeypatch):
    scheduler = Mock(running=False)
    monkeypatch.setattr(scheduler_service, "scheduler", scheduler)
    monkeypatch.setattr(scheduler_service.settings, "CORRELATION_WORKER_ENABLED", True)

    scheduler_service.start_scheduler()

    job_ids = {call.kwargs["id"] for call in scheduler.add_job.call_args_list}
    assert job_ids == {
        "monitor_devices",
        "collect_snmp_interface_samples",
        "collect_snmp_system_snapshots",
        "correlation_worker",
    }
    scheduler.start.assert_called_once_with()
