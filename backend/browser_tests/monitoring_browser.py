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
        path = route.request.url.removeprefix(ORIGIN).split("?", 1)[0]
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


SCORE_CARDS = [
    ("/analytics/health-score", "health_score", "health-score"),
    ("/gaming/experience", "gaming_score", "gaming-score"),
    ("/streaming/experience", "streaming_score", "streaming-score"),
    ("/video-calls/experience", "video_call_score", "video-score"),
]


def add_score_quality(data, status="READY"):
    data["available"] = status == "READY"
    data["data_quality"] = {
        "status": status,
        "device_id": 3,
        "latest_sample_at": "2026-12-13T17:00:00Z",
        "complete_samples": 3 if status == "READY" else 0,
        "window_seconds": 300,
    }


@pytest.mark.parametrize("path,field,element", SCORE_CARDS)
@pytest.mark.parametrize(
    "reason,label",
    [
        ("NO_DATA", "No measurements available"),
        ("STALE", "Measurements are too old"),
        ("FUTURE_TIMESTAMP", "Measurement timestamp is in the future"),
        ("INCOMPLETE", "Latest measurement is incomplete or invalid"),
        ("INSUFFICIENT_SAMPLES", "Waiting for enough complete measurements"),
    ],
)
def test_score_quality_reason_is_visible(ui, path, field, element, reason, label):
    page, state = ui
    configure_overview(state)
    data = state["overview"][path]["data"]
    add_score_quality(data, reason)
    data[field] = None

    open_page(page)

    expect(page.locator(f"#{element}")).to_have_text("Unavailable")
    expect(page.locator(f"#{element}-quality")).to_contain_text(label)
    expect(page.locator(f"#{element}-quality")).to_contain_text("Device #3")
    expect(page.locator("#api-status")).to_have_text("Overview incomplete")


@pytest.mark.parametrize("path,field,element", SCORE_CARDS)
def test_score_quality_can_recover_and_clear_after_http_failure(
    ui, path, field, element
):
    page, state = ui
    configure_overview(state)
    data = state["overview"][path]["data"]
    original_score = data[field]
    add_score_quality(data, "STALE")
    data[field] = None

    open_page(page)
    expect(page.locator(f"#{element}")).to_have_text("Unavailable")

    add_score_quality(data)
    data[field] = original_score
    page.get_by_role("button", name="Refresh overview", exact=True).click()

    expect(page.locator(f"#{element}")).not_to_have_text("Unavailable")
    expect(page.locator(f"#{element}-quality")).to_contain_text(
        "Recent complete measurements"
    )
    expect(page.locator(f"#{element}-quality")).to_contain_text(
        "3 complete samples in 300 s"
    )

    state["overview"][path]["status"] = 500
    page.get_by_role("button", name="Refresh overview", exact=True).click()

    expect(page.locator(f"#{element}")).to_have_text("Unavailable")
    expect(page.locator(f"#{element}-quality")).to_have_text(
        "Measurement details unavailable."
    )


def configure_measured_overview(state, device_id=3):
    configure_overview(state)
    for path, _, _ in SCORE_CARDS:
        data = state["overview"][path]["data"]
        add_score_quality(data)
        data["data_quality"]["device_id"] = device_id


def test_score_requests_use_selected_device(ui):
    page, state = ui
    configure_measured_overview(state)
    requests = []
    page.on("request", lambda request: requests.append(request.url))

    open_page(page)
    expect(page.locator("#api-status")).to_have_text("Overview loaded")

    for path, _, _ in SCORE_CARDS[1:]:
        assert f"{ORIGIN}{path}?device_id=3" in requests
    expect(page.locator("#gaming-score-quality")).to_contain_text("Device #3")


def test_score_from_another_device_is_discarded(ui):
    page, state = ui
    configure_measured_overview(state)
    state["overview"]["/gaming/experience"]["data"]["data_quality"]["device_id"] = 9

    open_page(page)

    expect(page.locator("#gaming-score")).to_have_text("Unavailable")
    expect(page.locator("#gaming-score-quality")).not_to_contain_text("Device #9")
    expect(page.locator("#streaming-score")).to_have_text("80/100")
    expect(page.locator("#api-status")).to_have_text("Overview incomplete")


def test_refresh_selects_device_again(ui):
    page, state = ui
    configure_measured_overview(state)
    requests = []
    page.on("request", lambda request: requests.append(request.url))

    open_page(page)
    expect(page.locator("#api-status")).to_have_text("Overview loaded")

    for path, _, _ in SCORE_CARDS:
        state["overview"][path]["data"]["data_quality"]["device_id"] = 7
    requests.clear()
    page.get_by_role("button", name="Refresh overview", exact=True).click()

    expect(page.locator("#health-score-quality")).to_contain_text("Device #7")
    expect(page.locator("#gaming-score-quality")).to_contain_text("Device #7")
    expect(page.locator("#api-status")).to_have_text("Overview loaded")

    for path, _, _ in SCORE_CARDS[1:]:
        assert f"{ORIGIN}{path}?device_id=7" in requests
        assert f"{ORIGIN}{path}?device_id=3" not in requests


def test_explicit_device_stays_selected_until_cleared(ui):
    page, state = ui
    configure_measured_overview(state)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    open_page(page)
    button = page.get_by_role("button", name="Refresh overview", exact=True)
    expect(button).to_be_enabled()

    selector = page.locator("#overview-device")
    selector.fill("7")

    for _ in range(2):
        configure_measured_overview(state, device_id=7)
        requests.clear()
        button.click()
        expect(button).to_be_enabled()
        expect(page.locator("#health-score-quality")).to_contain_text("Device #7")
        expect(selector).to_have_value("7")
        for path, _, _ in SCORE_CARDS:
            assert f"{ORIGIN}{path}?device_id=7" in requests
            assert f"{ORIGIN}{path}" not in requests

    configure_measured_overview(state, device_id=3)
    selector.fill("")
    requests.clear()
    button.click()
    expect(button).to_be_enabled()
    expect(page.locator("#health-score-quality")).to_contain_text("Device #3")
    expect(selector).to_have_value("")
    assert f"{ORIGIN}/analytics/health-score" in requests
    for path, _, _ in SCORE_CARDS[1:]:
        assert f"{ORIGIN}{path}?device_id=3" in requests


def test_explicit_device_without_data_does_not_fall_back(ui):
    page, state = ui
    configure_measured_overview(state)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    open_page(page)
    button = page.get_by_role("button", name="Refresh overview", exact=True)
    expect(button).to_be_enabled()

    configure_measured_overview(state, device_id=999)
    for path, field, _ in SCORE_CARDS:
        data = state["overview"][path]["data"]
        add_score_quality(data, "NO_DATA")
        data["data_quality"]["device_id"] = 999
        data[field] = None

    page.locator("#overview-device").fill("999")
    requests.clear()
    button.click()
    expect(button).to_be_enabled()

    for path, _, element in SCORE_CARDS:
        assert f"{ORIGIN}{path}?device_id=999" in requests
        expect(page.locator(f"#{element}")).to_have_text("Unavailable")
        expect(page.locator(f"#{element}-quality")).to_contain_text("Device #999")
    expect(page.locator("#overview-device")).to_have_value("999")


def test_explicit_device_rejects_health_from_another_device(ui):
    page, state = ui
    configure_measured_overview(state)
    open_page(page)
    button = page.get_by_role("button", name="Refresh overview", exact=True)
    expect(button).to_be_enabled()

    configure_measured_overview(state, device_id=7)
    data = state["overview"]["/analytics/health-score"]["data"]
    data["data_quality"]["device_id"] = 9
    page.locator("#overview-device").fill("7")
    button.click()
    expect(button).to_be_enabled()

    expect(page.locator("#health-score")).to_have_text("Unavailable")
    expect(page.locator("#health-score-quality")).not_to_contain_text("Device #9")
    expect(page.locator("#gaming-score-quality")).to_contain_text("Device #7")
    expect(page.locator("#api-status")).to_have_text("Overview incomplete")


@pytest.mark.parametrize("value", ["0", "-1", "1.5"])
def test_invalid_device_id_does_not_request_scores(ui, value):
    page, state = ui
    configure_measured_overview(state)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    open_page(page)
    button = page.get_by_role("button", name="Refresh overview", exact=True)
    expect(button).to_be_enabled()

    page.locator("#overview-device").fill(value)
    requests.clear()
    button.click()

    expect(button).to_be_enabled()
    expect(page.locator("#overview-device")).to_be_enabled()
    assert requests == []
    expect(page.locator("#health-score-quality")).to_contain_text("Device #3")


@pytest.mark.parametrize(
    "score,color,state_name",
    [
        (0, "rgb(255, 133, 133)", "poor"),
        (59, "rgb(255, 133, 133)", "poor"),
        (60, "rgb(248, 202, 98)", "warning"),
        (79, "rgb(248, 202, 98)", "warning"),
        (80, None, "good"),
        (100, None, "good"),
    ],
)
def test_score_visual_thresholds(ui, score, color, state_name):
    page, state = ui
    configure_measured_overview(state)
    for path, field, _ in SCORE_CARDS:
        state["overview"][path]["data"][field] = score

    open_page(page)
    button = page.get_by_role("button", name="Refresh overview", exact=True)
    expect(button).to_be_enabled()

    if color is None:
        color = page.evaluate(
            """() => {
                const probe = document.createElement("span");
                probe.style.color = "var(--green)";
                document.body.append(probe);
                const color = getComputedStyle(probe).color;
                probe.remove();
                return color;
            }"""
        )

    for _, _, element in SCORE_CARDS:
        expect(page.locator(f"#{element}")).to_have_css("color", color)
        expect(page.locator(f"#{element}")).to_have_attribute(
            "data-score-state", state_name
        )

    for name in ("gaming", "streaming", "video"):
        expect(page.locator(f"#{name}-status")).to_have_css("color", color)
        expect(page.locator(f"#{name}-progress")).to_have_css("background-color", color)
    expect(page.locator("#health-grade")).to_have_css("color", color)
    expect(page.locator("#ring-value")).to_have_css("color", color)
    assert color in page.locator("#health-ring").evaluate(
        "element => getComputedStyle(element).backgroundImage"
    )


def test_unavailable_visuals_fit_and_recover(ui):
    page, state = ui
    configure_measured_overview(state)
    open_page(page)
    button = page.get_by_role("button", name="Refresh overview", exact=True)
    expect(button).to_be_enabled()

    for path, _, _ in SCORE_CARDS:
        state["overview"][path]["status"] = 500
    button.click()
    expect(button).to_be_enabled()

    for _, _, element in SCORE_CARDS:
        expect(page.locator(f"#{element}")).to_have_text("Unavailable")
        expect(page.locator(f"#{element}")).to_have_attribute(
            "data-score-state", "unavailable"
        )

    expect(page.locator(".health-score span:last-child")).to_be_hidden()
    expect(page.locator("#ring-value")).to_have_css("font-size", "19px")
    expect(page.locator("#ring-value")).to_have_css(
        "color",
        page.locator("#health-grade").evaluate(
            "element => getComputedStyle(element).color"
        ),
    )
    bounds = page.locator("#ring-value").bounding_box()
    ring = page.locator("#health-ring").bounding_box()
    assert bounds is not None and ring is not None
    assert bounds["x"] >= ring["x"] + 16
    assert bounds["x"] + bounds["width"] <= ring["x"] + ring["width"] - 16

    configure_measured_overview(state)
    button.click()
    expect(button).to_be_enabled()

    expect(page.locator(".health-score span:last-child")).to_be_visible()
    expect(page.locator("#ring-value")).to_have_text("72")
    expect(page.locator("#ring-value")).to_have_css("font-size", "42px")
    expect(page.locator("#health-score")).to_have_attribute(
        "data-score-state", "warning"
    )
    expect(page.locator("#streaming-score")).to_have_attribute(
        "data-score-state", "good"
    )
