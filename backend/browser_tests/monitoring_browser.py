"""Monitoring dashboard behavior with intercepted health endpoints."""

import json
import runpy
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

MODULE = Path(__file__).resolve().parents[1] / "app/api/portfolio_dashboard.py"
HTML = runpy.run_path(str(MODULE))["get_portfolio_dashboard"]().body.decode()
ORIGIN = "http://netpulse.test"
NAMES = (
    "monitor_devices",
    "collect_snmp_system_snapshots",
    "collect_snmp_interface_samples",
)


def payload(health="healthy", status="healthy"):
    return {
        "status": status,
        "database": "ok",
        "checked_at": "2026-12-13T15:00:00Z",
        "tasks": [
            {
                "task_name": name,
                "health": health,
                "started_at": "2026-12-13T14:59:50Z",
                "succeeded_count": 1,
                "attempted_count": 3,
                "failed_count": 2,
            }
            for name in NAMES
        ],
    }


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def ui(browser):
    context = browser.new_context()
    page = context.new_page()
    state = {
        "monitoring": payload(),
        "http": 200,
        "api_ready": True,
        "abort": False,
        "errors": [],
    }
    page.on("pageerror", lambda error: state["errors"].append(str(error)))

    def respond(route):
        path = route.request.url.removeprefix(ORIGIN)
        if path == "/portfolio":
            route.fulfill(content_type="text/html", body=HTML)
            return
        if path == "/health/monitoring":
            if state["abort"]:
                route.abort()
                return
            data = state["monitoring"]
            status = state["http"]
        elif path == "/health/ready":
            status = 200 if state["api_ready"] else 503
            data = {"status": "ready" if state["api_ready"] else "not_ready"}
        else:
            status = 200
            data = [] if path == "/notifications/history" else {}

        route.fulfill(
            status=status,
            content_type="application/json",
            body=json.dumps(data),
        )

    context.route("**/*", respond)
    yield page, state
    errors = list(state["errors"])
    context.close()
    assert errors == [], f"JavaScript errors: {errors}"


def open_page(page):
    page.goto(f"{ORIGIN}/portfolio")
    expect(page.locator("#monitoring-refresh")).to_be_enabled()


def refresh(page):
    page.get_by_role("button", name="Refresh monitoring", exact=True).click()


def test_healthy_collection(ui):
    page, _ = ui
    open_page(page)

    expect(page.locator("#monitoring-summary")).to_have_text("Collection tasks healthy")
    expect(page.locator("#monitoring-api")).to_have_text("API availability: ready")
    expect(page.locator("#monitoring-rows tr")).to_have_count(3)
    expect(page.locator("#monitoring-rows tr").first).to_contain_text("Device ping")
    expect(page.locator("#monitoring-rows tr").first).to_contain_text("1 / 3")
    expect(page.locator("#monitoring-checked")).to_contain_text("Server check:")


@pytest.mark.parametrize(
    ("health", "label"),
    [
        ("partial", "Partial collection"),
        ("failed", "Failed"),
        ("stale", "Overdue"),
        ("stuck", "Running too long"),
        ("never_run", "Not yet run"),
        ("clock_error", "Clock error"),
    ],
)
def test_degraded_503_keeps_task_details(ui, health, label):
    page, state = ui
    state["monitoring"] = payload(health, "degraded")
    state["http"] = 503
    open_page(page)

    expect(page.locator("#monitoring-summary")).to_have_text(
        "Collection needs attention"
    )
    expect(page.locator("#monitoring-rows tr")).to_have_count(3)
    expect(page.locator("#monitoring-rows tr").first).to_contain_text(label)
    expect(page.locator("#monitoring-api")).to_have_text("API availability: ready")


@pytest.mark.parametrize(
    ("health", "status", "message"),
    [
        ("running", "running", "Collection running: outcome pending"),
        ("idle", "idle", "Collection idle: no devices"),
    ],
)
def test_pending_and_empty_are_explicit(ui, health, status, message):
    page, state = ui
    state["monitoring"] = payload(health, status)
    open_page(page)

    expect(page.locator("#monitoring-summary")).to_have_text(message)


def test_failed_refresh_clears_rows_and_can_recover(ui):
    page, state = ui
    open_page(page)
    expect(page.locator("#monitoring-rows tr")).to_have_count(3)

    state["abort"] = True
    refresh(page)
    expect(page.locator("#monitoring-summary")).to_contain_text(
        "Monitoring status unavailable"
    )
    expect(page.locator("#monitoring-rows tr")).to_have_count(0)
    expect(page.locator("#monitoring-refresh")).to_be_enabled()

    state["abort"] = False
    refresh(page)
    expect(page.locator("#monitoring-summary")).to_have_text("Collection tasks healthy")
    expect(page.locator("#monitoring-rows tr")).to_have_count(3)


def test_database_unavailable_is_not_healthy(ui):
    page, state = ui
    state["http"] = 503
    state["monitoring"] = {"status": "unavailable", "tasks": []}
    open_page(page)

    expect(page.locator("#monitoring-summary")).to_contain_text(
        "Monitoring status unavailable"
    )
    expect(page.locator("#monitoring-rows tr")).to_have_count(0)


def test_duplicate_tasks_are_rejected(ui):
    page, state = ui
    state["monitoring"]["tasks"][1]["task_name"] = NAMES[0]
    open_page(page)

    expect(page.locator("#monitoring-summary")).to_contain_text(
        "Monitoring status unavailable"
    )
    expect(page.locator("#monitoring-rows tr")).to_have_count(0)


def test_api_readiness_is_independent(ui):
    page, state = ui
    state["api_ready"] = False
    open_page(page)

    expect(page.locator("#monitoring-api")).to_have_text("API availability: not ready")
    expect(page.locator("#monitoring-summary")).to_have_text("Collection tasks healthy")
