"""Execution tracking must not hide collection or persistence failures."""

from unittest.mock import Mock

import pytest

from app.services import monitoring_task_execution_service as module
from app.services.monitoring_task_result import MonitoringTaskResult


@pytest.fixture
def tracking(monkeypatch):
    databases = [Mock(), Mock()]
    contexts = []
    for db in databases:
        context = Mock()
        context.__enter__ = Mock(return_value=db)
        context.__exit__ = Mock(return_value=False)
        contexts.append(context)

    monkeypatch.setattr(module, "SessionLocal", Mock(side_effect=contexts))
    repository = Mock()
    repository.begin.return_value = "run-1"
    repository.finish.return_value = True
    monkeypatch.setattr(module, "MonitoringTaskStateRepository", repository)
    return databases, repository


def test_start_is_committed_before_collection(tracking):
    databases, repository = tracking
    expected = MonitoringTaskResult(attempted=2, succeeded=1, failed=1)

    def collect():
        databases[0].commit.assert_called_once()
        repository.finish.assert_not_called()
        return expected

    assert module.run_monitored_task("interfaces", collect) is expected
    repository.begin.assert_called_once_with(databases[0], "interfaces")
    args = repository.finish.call_args
    assert args.args == (databases[1], "interfaces", "run-1")
    assert args.kwargs["attempted"] == 2
    assert args.kwargs["succeeded"] == 1
    assert args.kwargs["failed"] == 1
    assert args.kwargs["fatal"] is False
    assert args.kwargs["duration_seconds"] >= 0
    databases[1].commit.assert_called_once()


def test_collection_exception_is_recorded_and_propagated(tracking):
    databases, repository = tracking
    error = RuntimeError("collection failed")

    with pytest.raises(RuntimeError, match="collection failed"):
        module.run_monitored_task("interfaces", Mock(side_effect=error))

    assert repository.finish.call_args.kwargs["fatal"] is True
    assert repository.finish.call_args.kwargs["attempted"] == 0
    databases[1].commit.assert_called_once()


def test_invalid_return_is_not_recorded_as_success(tracking):
    _, repository = tracking

    with pytest.raises(TypeError, match="must return"):
        module.run_monitored_task("interfaces", Mock(return_value=None))

    assert repository.finish.call_args.kwargs["fatal"] is True


def test_start_failure_prevents_untracked_collection(tracking):
    databases, _ = tracking
    databases[0].commit.side_effect = RuntimeError("database unavailable")
    collect = Mock()

    with pytest.raises(RuntimeError, match="database unavailable"):
        module.run_monitored_task("interfaces", collect)

    collect.assert_not_called()


def test_outdated_execution_cannot_report_success(tracking):
    databases, repository = tracking
    repository.finish.return_value = False

    with pytest.raises(RuntimeError, match="no longer current"):
        module.run_monitored_task(
            "interfaces", Mock(return_value=MonitoringTaskResult())
        )

    databases[1].commit.assert_not_called()


def test_finish_failure_is_propagated(tracking):
    databases, repository = tracking
    repository.finish.side_effect = RuntimeError("write failed")

    with pytest.raises(RuntimeError, match="write failed"):
        module.run_monitored_task(
            "interfaces", Mock(return_value=MonitoringTaskResult())
        )

    databases[1].commit.assert_not_called()
