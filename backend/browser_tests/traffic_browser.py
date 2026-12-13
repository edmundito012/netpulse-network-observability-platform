"""Browser behavior tests with intercepted APIs and no live services."""

import json
import runpy
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from playwright.sync_api import expect, sync_playwright

PAGE_MODULE = (
    Path(__file__).resolve().parents[1] / "app" / "api" / "portfolio_traffic.py"
)
HTML = runpy.run_path(str(PAGE_MODULE))["TRAFFIC_HTML"]
ORIGIN = "http://netpulse.test"


def sample(**changes):
    result = {
        "device_id": 3,
        "interface_index": 2,
        "name": "eth0",
        "oper_status": 1,
        "collected_at": "2026-12-13T14:17:47Z",
        "in_mbps": "1.25",
        "out_mbps": "0",
        "age_seconds": 10,
        "is_stale": False,
        "timestamp_in_future": False,
    }
    result.update(changes)
    return result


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
        "login_status": 200,
        "traffic_status": 200,
        "samples": [sample()],
        "traffic_requests": [],
        "errors": [],
    }
    page.on("pageerror", lambda error: state["errors"].append(str(error)))

    def respond(route):
        request = route.request
        path = request.url.removeprefix(ORIGIN)
        status = 200

        if path == "/portfolio/traffic":
            route.fulfill(content_type="text/html", body=HTML)
            return
        if path == "/auth/login":
            assert request.method == "POST"
            form = parse_qs(request.post_data)
            assert form["username"] == ["viewer@example.com"]
            assert form["password"] == ["browser-test-password"]
            status = state["login_status"]
            payload = {"access_token": "browser-test-token"}
        elif path == "/api/v1/devices/":
            assert request.headers["authorization"] == "Bearer browser-test-token"
            payload = [
                {"id": 3, "name": "Simulator"},
                {"id": 4, "name": "Empty device"},
            ]
        elif path.endswith("/interfaces/traffic"):
            assert request.headers["authorization"] == "Bearer browser-test-token"
            state["traffic_requests"].append(path)
            status = state["traffic_status"]
            payload = state["samples"] if "/devices/3/" in path else []
        else:
            route.abort()
            return

        route.fulfill(
            status=status,
            content_type="application/json",
            body=json.dumps(payload),
        )

    context.route("**/*", respond)
    page.goto(f"{ORIGIN}/portfolio/traffic")
    yield page, state
    errors = list(state["errors"])
    context.close()
    assert errors == [], f"JavaScript errors: {errors}"


def login(page):
    page.get_by_label("Email", exact=True).fill("viewer@example.com")
    page.get_by_label("Password", exact=True).fill("browser-test-password")
    page.get_by_role("button", name="Sign in", exact=True).click()


def test_login_rates_zero_and_logout(ui):
    page, state = ui
    expect(page.locator("#traffic-panel")).to_be_hidden()
    assert state["traffic_requests"] == []

    login(page)

    expect(page.locator("#rows tr")).to_have_count(1)
    cells = page.locator("#rows tr td")
    expect(cells.nth(0)).to_have_text("eth0 (#2)")
    expect(cells.nth(2)).to_have_text("1.25")
    expect(cells.nth(3)).to_have_text("0")
    expect(cells.nth(5)).to_contain_text("Recent sample")
    expect(page.locator("#password")).to_have_value("")

    page.get_by_role("button", name="Sign out").click()
    expect(page.locator("#login-panel")).to_be_visible()
    expect(page.locator("#traffic-panel")).to_be_hidden()
    expect(page.locator("#rows tr")).to_have_count(0)
    expect(page.locator("#device option")).to_have_count(0)


def test_invalid_credentials(ui):
    page, state = ui
    state["login_status"] = 401
    login(page)

    expect(page.locator("#message")).to_have_text("Invalid email or password.")
    expect(page.locator("#traffic-panel")).to_be_hidden()
    expect(page.locator("#password")).to_have_value("")
    assert state["traffic_requests"] == []


def test_switch_device_and_refresh(ui):
    page, state = ui
    login(page)
    expect(page.locator("#rows tr")).to_have_count(1)

    page.locator("#device").select_option("4")
    expect(page.locator("#summary")).to_contain_text(
        "No interface samples have been collected"
    )
    expect(page.locator("#rows tr")).to_have_count(0)

    page.locator("#device").select_option("3")
    expect(page.locator("#rows tr")).to_have_count(1)

    state["samples"] = [sample(in_mbps="2.5")]
    page.get_by_role("button", name="Refresh", exact=True).click()
    expect(page.locator("#rows tr td").nth(2)).to_have_text("2.5")


def test_missing_rates_and_quality_flags(ui):
    page, state = ui
    state["samples"] = [
        sample(in_mbps=None, out_mbps=None, is_stale=True, age_seconds=181),
        sample(
            interface_index=3,
            name="eth1",
            timestamp_in_future=True,
            age_seconds=0,
        ),
    ]
    login(page)

    expect(page.locator("#rows tr")).to_have_count(2)
    first = page.locator("#rows tr").nth(0)
    expect(first.locator("td").nth(2)).to_have_text("Unavailable")
    expect(first.locator("td").nth(3)).to_have_text("Unavailable")
    expect(first.locator("td").nth(5)).to_contain_text("Old data")
    expect(page.locator("#rows tr").nth(1)).to_contain_text("Future timestamp")


def test_expired_session_clears_display(ui):
    page, state = ui
    login(page)
    expect(page.locator("#rows tr")).to_have_count(1)

    state["traffic_status"] = 401
    page.get_by_role("button", name="Refresh", exact=True).click()

    expect(page.locator("#login-panel")).to_be_visible()
    expect(page.locator("#message")).to_contain_text("session has expired")
    expect(page.locator("#rows tr")).to_have_count(0)
    expect(page.locator("#device option")).to_have_count(0)


def test_server_error_can_be_retried(ui):
    page, state = ui
    login(page)
    expect(page.locator("#rows tr")).to_have_count(1)

    state["traffic_status"] = 500
    page.get_by_role("button", name="Refresh", exact=True).click()
    expect(page.locator("#message")).to_have_text("Request failed. Please try again.")
    expect(page.locator("#rows tr")).to_have_count(0)
    expect(page.locator("#refresh")).to_be_enabled()

    state["traffic_status"] = 200
    page.get_by_role("button", name="Refresh", exact=True).click()
    expect(page.locator("#rows tr")).to_have_count(1)


def test_interface_name_is_rendered_as_text(ui):
    page, state = ui
    name = '<img src=x onerror="window.injected=true">'
    state["samples"] = [sample(name=name)]
    login(page)

    expect(page.locator("#rows tr td").nth(0)).to_have_text(f"{name} (#2)")
    expect(page.locator("#rows img")).to_have_count(0)
    assert page.evaluate("window.injected === undefined")


def test_reload_ends_dashboard_session(ui):
    page, state = ui
    login(page)
    expect(page.locator("#rows tr")).to_have_count(1)
    requests_before = len(state["traffic_requests"])

    page.reload()

    expect(page.locator("#login-panel")).to_be_visible()
    expect(page.locator("#traffic-panel")).to_be_hidden()
    expect(page.locator("#rows tr")).to_have_count(0)
    assert len(state["traffic_requests"]) == requests_before
