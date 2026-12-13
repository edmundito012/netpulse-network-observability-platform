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
        elif path in state.get("overview", {}):
            override = state["overview"][path]
            if override.get("abort"):
                route.abort()
                return
            route.fulfill(
                status=override.get("status", 200),
                content_type="application/json",
                body=(
                    override["raw"]
                    if "raw" in override
                    else json.dumps(override["data"])
                ),
            )
            return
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


def configure_overview(state):
    state["overview"] = {
        "/analytics/health-score": {
            "data": {
                "health_score": 72,
                "grade": "B",
                "bottleneck": "latency",
                "recommendation": "Review latency",
            }
        },
        "/gaming/experience": {
            "data": {"gaming_score": 60, "competitive_ready": False}
        },
        "/streaming/experience": {
            "data": {
                "streaming_score": 80,
                "quality": "GOOD",
                "recommended_resolution": "1080p",
            }
        },
        "/video-calls/experience": {
            "data": {"video_call_score": 90, "zoom_ready": True}
        },
        "/analytics/sla": {
            "data": {"overall_compliance_percent": 99.5, "status": "PASS"}
        },
        "/notifications/history": {"data": []},
    }


def test_overview_displays_real_results(ui):
    page, state = ui
    configure_overview(state)
    open_page(page)

    expect(page.locator("#api-status")).to_have_text("Overview loaded")
    expect(page.locator("#health-score")).to_have_text("72")
    expect(page.locator("#gaming-score")).to_have_text("60/100")
    expect(page.locator("#streaming-score")).to_have_text("80/100")
    expect(page.locator("#video-score")).to_have_text("90/100")
    expect(page.locator("#sla-compliance")).to_have_text("99.5%")


@pytest.mark.parametrize(
    ("path", "selector"),
    [
        ("/analytics/health-score", "#health-score"),
        ("/gaming/experience", "#gaming-score"),
        ("/streaming/experience", "#streaming-score"),
        ("/video-calls/experience", "#video-score"),
        ("/analytics/sla", "#sla-compliance"),
    ],
)
def test_overview_http_failure_is_explicit(ui, path, selector):
    page, state = ui
    configure_overview(state)
    state["overview"][path]["status"] = 500
    open_page(page)

    expect(page.locator(selector)).to_have_text("Unavailable")
    expect(page.locator("#api-status")).to_have_text("Overview incomplete")
    expect(page.locator("#monitoring-api")).to_have_text("API availability: ready")


@pytest.mark.parametrize("value", [None, "94", -1, 101, True])
def test_overview_rejects_invalid_scores(ui, value):
    page, state = ui
    configure_overview(state)
    state["overview"]["/analytics/health-score"]["data"]["health_score"] = value
    open_page(page)

    expect(page.locator("#health-score")).to_have_text("Unavailable")
    expect(page.locator("#ring-value")).to_have_text("Unavailable")
    expect(page.locator("#gaming-score")).to_have_text("60/100")


def test_overview_zero_is_valid(ui):
    page, state = ui
    configure_overview(state)
    state["overview"]["/analytics/health-score"]["data"]["health_score"] = 0
    state["overview"]["/gaming/experience"]["data"]["gaming_score"] = 0
    open_page(page)

    expect(page.locator("#health-score")).to_have_text("0")
    expect(page.locator("#gaming-score")).to_have_text("0/100")
    expect(page.locator("#api-status")).to_have_text("Overview loaded")


def test_overview_failed_retry_clears_previous_values_and_recovers(ui):
    page, state = ui
    configure_overview(state)
    open_page(page)
    expect(page.locator("#api-status")).to_have_text("Overview loaded")

    state["overview"]["/analytics/health-score"]["abort"] = True
    page.get_by_role("button", name="Refresh overview", exact=True).click()

    expect(page.locator("#health-score")).to_have_text("Unavailable")
    expect(page.locator("#health-grade")).to_have_text("Unavailable")
    expect(page.locator("#bottleneck")).to_have_text("Unavailable")
    expect(page.locator("#gaming-score")).to_have_text("60/100")
    expect(page.locator("#api-status")).to_have_text("Overview incomplete")
    expect(page.locator("#overview-refresh")).to_be_enabled()

    state["overview"]["/analytics/health-score"]["abort"] = False
    state["overview"]["/analytics/health-score"]["data"]["health_score"] = 55
    page.get_by_role("button", name="Refresh overview", exact=True).click()

    expect(page.locator("#health-score")).to_have_text("55")
    expect(page.locator("#api-status")).to_have_text("Overview loaded")


def test_overview_malformed_json_is_unavailable(ui):
    page, state = ui
    configure_overview(state)
    state["overview"]["/streaming/experience"] = {"raw": "invalid JSON"}
    open_page(page)

    expect(page.locator("#streaming-score")).to_have_text("Unavailable")
    expect(page.locator("#video-score")).to_have_text("90/100")


def test_notification_failure_is_different_from_empty_history(ui):
    page, state = ui
    configure_overview(state)
    state["overview"]["/notifications/history"]["status"] = 503
    open_page(page)

    expect(page.locator("#notifications")).to_have_text(
        "Notification history unavailable."
    )
    expect(page.locator("#api-status")).to_have_text("Overview incomplete")

    state["overview"]["/notifications/history"]["status"] = 200
    page.get_by_role("button", name="Refresh overview", exact=True).click()

    expect(page.locator("#notifications")).to_contain_text("No notifications recorded")
    expect(page.locator("#api-status")).to_have_text("Overview loaded")
