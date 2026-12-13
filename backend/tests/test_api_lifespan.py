"""API lifecycle must not start monitoring jobs."""

import asyncio
from unittest.mock import Mock

import pytest

from app import main
from app.services import api_state_service


@pytest.mark.asyncio
async def test_api_lifespan_refreshes_and_stops_its_state_task(monkeypatch):
    refresh = Mock(return_value=({}, {}))
    started = asyncio.Event()
    finished = asyncio.Event()

    async def loop(stop):
        started.set()
        await stop.wait()
        finished.set()

    monkeypatch.setattr(main, "refresh_api_state", refresh)
    monkeypatch.setattr(main, "api_state_loop", loop)

    async with main.lifespan(main.app):
        await asyncio.wait_for(started.wait(), timeout=2)
        assert main.app.state.startup_complete is True
        refresh.assert_called_once_with()

    assert main.app.state.startup_complete is False
    assert finished.is_set()


@pytest.mark.asyncio
async def test_api_startup_failure_does_not_report_started(monkeypatch):
    def fail():
        raise RuntimeError("Database unavailable")

    monkeypatch.setattr(main, "refresh_api_state", fail)
    main.app.state.startup_complete = False

    with pytest.raises(RuntimeError, match="Database unavailable"):
        async with main.lifespan(main.app):
            pytest.fail("Startup should have failed")

    assert main.app.state.startup_complete is False


@pytest.mark.asyncio
async def test_api_state_loop_stops_after_active_refresh(monkeypatch):
    stop = asyncio.Event()
    calls = []

    async def refresh():
        calls.append("refreshed")
        stop.set()

    monkeypatch.setattr(api_state_service, "refresh_and_broadcast", refresh)

    await asyncio.wait_for(api_state_service.api_state_loop(stop), timeout=2)

    assert calls == ["refreshed"]
