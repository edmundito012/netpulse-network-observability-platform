"""Interface traffic dashboard backed by authenticated device APIs."""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/portfolio/traffic", tags=["Portfolio"])


@router.get("", response_class=HTMLResponse, include_in_schema=False)
def get_traffic_portfolio() -> HTMLResponse:
    return HTMLResponse(
        content=TRAFFIC_HTML,
        headers={"Cache-Control": "no-store"},
    )


TRAFFIC_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Interface Traffic | NetPulse</title>
<style>
:root { color-scheme: dark; font-family: system-ui, sans-serif; }
body { margin: 0; background: #091321; color: #e8eef8; }
main { max-width: 1200px; margin: auto; padding: 32px 20px; }
a { color: #86c7ff; }
header, .controls { display: flex; gap: 16px; align-items: center;
    flex-wrap: wrap; justify-content: space-between; }
h1 { margin-bottom: 8px; }
p, small { color: #a6b6cd; }
.panel { background: #122137; border: 1px solid #293d59;
    border-radius: 16px; padding: 24px; margin-top: 24px; }
form { display: flex; gap: 16px; align-items: end; flex-wrap: wrap; }
label { display: grid; gap: 8px; }
input, select, button { font: inherit; border-radius: 8px;
    padding: 11px; border: 1px solid #415777; }
input, select { background: #091321; color: #e8eef8; }
button { background: #8bc7ff; color: #071321; cursor: pointer; }
button:disabled { opacity: .5; cursor: wait; }
button.secondary { background: transparent; color: #e8eef8; }
:focus-visible { outline: 3px solid #a7dbff; outline-offset: 3px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; min-width: 760px; }
th, td { padding: 15px 12px; text-align: left;
    border-bottom: 1px solid #293d59; }
th { color: #a6b6cd; font-size: .85rem; }
.badge { display: inline-block; padding: 4px 8px; border-radius: 6px;
    background: #273e59; }
.good { color: #86e3b2; }
.warning { color: #ffce80; }
#message { min-height: 24px; margin-top: 20px; }
[hidden] { display: none !important; }
</style>
</head>
<body>
<main>
<header>
<div>
<a href="/portfolio">NetPulse overview</a>
<h1>Interface Traffic</h1>
<p>Latest collected traffic per network interface.</p>
</div>
<button id="logout" class="secondary" hidden>Sign out</button>
</header>

<section class="panel" id="login-panel">
<h2>Sign in to NetPulse</h2>
<p>Available to administrators, operators and viewers.</p>
<form id="login-form">
<label>Email
<input id="email" type="email" autocomplete="username" required>
</label>
<label>Password
<input id="password" type="password" autocomplete="current-password" required>
</label>
<button id="signin" type="submit">Sign in</button>
</form>
<p><small>Your session ends when this page is reloaded or closed.</small></p>
</section>

<section class="panel" id="traffic-panel" hidden>
<div class="controls">
<label>Device
<select id="device" aria-label="Device"></select>
</label>
<button id="refresh" type="button">Refresh</button>
</div>
<p id="summary">Select a device to view its interfaces.</p>
<div class="table-wrap">
<table>
<caption>Latest SNMP interface samples</caption>
<thead><tr>
<th scope="col">Interface</th><th scope="col">State</th>
<th scope="col">Inbound Mbps</th><th scope="col">Outbound Mbps</th>
<th scope="col">Collected</th><th scope="col">Data quality</th>
</tr></thead>
<tbody id="rows"></tbody>
</table>
</div>
<p><small>Refresh reads stored samples. It does not trigger an SNMP poll.
Rates may be unavailable after a restart or without comparable samples.
Old rates remain visible and are labelled.</small></p>
</section>
<p id="message" role="status" aria-live="polite"></p>
</main>
<script>
"use strict";
const el = id => document.getElementById(id);
let token = null;
let generation = 0;
const states = {
    1: "Up", 2: "Down", 3: "Testing", 4: "Unknown",
    5: "Dormant", 6: "Not present", 7: "Lower layer down"
};

function message(text) { el("message").textContent = text; }

function signOut(text = "Signed out.") {
    token = null;
    generation++;
    el("rows").replaceChildren();
    el("device").replaceChildren();
    el("password").value = "";
    el("traffic-panel").hidden = true;
    el("logout").hidden = true;
    el("login-panel").hidden = false;
    message(text);
}

async function request(path) {
    const response = await fetch(path, {
        headers: {Authorization: `Bearer ${token}`},
        cache: "no-store"
    });
    if (response.status === 401) {
        signOut("Your session has expired. Sign in again.");
        throw new Error("Please sign in again.");
    }
    if (response.status === 403) {
        throw new Error("Your account does not have permission.");
    }
    if (response.status === 404) {
        throw new Error("Device not found. Sign in again to reload devices.");
    }
    if (!response.ok) throw new Error("Request failed. Please try again.");
    return response.json();
}

function rate(value) {
    if (value === null || value === undefined || value === "") {
        return "Unavailable";
    }
    const number = Number(value);
    if (!Number.isFinite(number) || number < 0) return "Unavailable";
    if (number > 0 && number < 0.000001) return "<0.000001";
    return number.toLocaleString("en-US", {maximumFractionDigits: 6});
}

function cell(row, value, className = "") {
    const td = document.createElement("td");
    td.textContent = value;
    td.className = className;
    row.append(td);
}

async function loadTraffic() {
    const id = el("device").value;
    const current = ++generation;
    el("rows").replaceChildren();
    if (!id || !token) return;
    el("refresh").disabled = true;
    el("summary").textContent = "Loading interface samples...";
    message("");
    try {
        const rows = await request(
            `/api/v1/devices/${encodeURIComponent(id)}/interfaces/traffic`
        );
        if (current !== generation) return;
        if (!Array.isArray(rows)) throw new Error("Unexpected traffic response.");
        const fragment = document.createDocumentFragment();
        for (const sample of rows) {
            const row = document.createElement("tr");
            cell(row, `${sample.name} (#${sample.interface_index})`);
            cell(row, states[sample.oper_status] || "Unknown");
            cell(row, rate(sample.in_mbps));
            cell(row, rate(sample.out_mbps));
            const timestamp = new Date(sample.collected_at);
            cell(row, Number.isNaN(timestamp.getTime())
                ? "Unavailable" : timestamp.toLocaleString());
            const quality = sample.timestamp_in_future ? "Future timestamp"
                : sample.is_stale ? "Old data" : "Recent sample";
            const age = Number(sample.age_seconds);
            cell(row, `${quality} · ${Number.isFinite(age)
                ? Math.floor(age) + " s old" : "age unavailable"}`,
                sample.timestamp_in_future || sample.is_stale ? "warning" : "good");
            fragment.append(row);
        }
        el("rows").replaceChildren(fragment);
        el("summary").textContent = rows.length
            ? `${rows.length} interfaces. Data quality was checked at this refresh.`
            : "No interface samples have been collected for this device.";
    } catch (error) {
        if (current === generation) {
            el("summary").textContent = "Traffic could not be loaded.";
            message(error.message);
        }
    } finally {
        if (current === generation) el("refresh").disabled = false;
    }
}

el("login-form").addEventListener("submit", async event => {
    event.preventDefault();
    const current = ++generation;
    el("signin").disabled = true;
    message("Signing in...");
    try {
        const body = new URLSearchParams({
            username: el("email").value.trim(),
            password: el("password").value
        });
        el("password").value = "";
        const response = await fetch("/auth/login", {
            method: "POST", body, cache: "no-store"
        });
        if (!response.ok) {
            throw new Error(response.status === 401
                ? "Invalid email or password." : "Sign-in failed. Please try again.");
        }
        const login = await response.json();
        if (current !== generation) return;
        if (!login.access_token) throw new Error("No access token was returned.");
        token = login.access_token;
        const devices = await request("/api/v1/devices/");
        if (current !== generation) return;
        if (!Array.isArray(devices)) throw new Error("Unexpected device response.");
        for (const device of devices) {
            const option = document.createElement("option");
            option.value = device.id;
            option.textContent = `${device.name} (#${device.id})`;
            el("device").append(option);
        }
        el("login-panel").hidden = true;
        el("traffic-panel").hidden = false;
        el("logout").hidden = false;
        el("refresh").disabled = devices.length === 0;
        if (devices.length) await loadTraffic();
        else {
            el("summary").textContent = "No devices are registered.";
            message("");
        }
    } catch (error) {
        if (current === generation) signOut(error.message);
    } finally {
        el("signin").disabled = false;
    }
});
el("logout").addEventListener("click", () => signOut());
el("device").addEventListener("change", loadTraffic);
el("refresh").addEventListener("click", loadTraffic);
</script>
</body>
</html>
"""
