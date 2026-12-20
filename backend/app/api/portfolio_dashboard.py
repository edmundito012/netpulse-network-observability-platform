from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(
    prefix="/portfolio",
    tags=["Portfolio"],
)


@router.get(
    "",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def get_portfolio_dashboard() -> HTMLResponse:
    return HTMLResponse(
        content=PORTFOLIO_HTML,
    )


PORTFOLIO_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">

    <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
    >

    <title>NetPulse | Network Observability</title>

    <style>
        :root {
            --background: #07111f;
            --surface: #0d1b2d;
            --surface-light: #13243a;
            --border: #203754;
            --text: #eef6ff;
            --muted: #91a4ba;
            --green: #2ee6a6;
            --blue: #54a6ff;
            --purple: #a78bfa;
            --yellow: #f5c451;
            --red: #ff6b7a;
        }

        * {
            box-sizing: border-box;
        }

        body {
            margin: 0;
            min-height: 100vh;
            font-family:
                Inter,
                ui-sans-serif,
                system-ui,
                -apple-system,
                BlinkMacSystemFont,
                "Segoe UI",
                sans-serif;
            background:
                radial-gradient(
                    circle at top right,
                    rgba(84, 166, 255, 0.13),
                    transparent 28%
                ),
                radial-gradient(
                    circle at top left,
                    rgba(46, 230, 166, 0.09),
                    transparent 24%
                ),
                var(--background);
            color: var(--text);
        }

        .container {
            width: min(1480px, calc(100% - 48px));
            margin: 0 auto;
            padding: 42px 0 70px;
        }

        .header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 30px;
            margin-bottom: 34px;
        }

        .brand {
            display: flex;
            align-items: center;
            gap: 18px;
        }

        .logo {
            width: 58px;
            height: 58px;
            display: grid;
            place-items: center;
            border: 1px solid rgba(84, 166, 255, 0.45);
            border-radius: 18px;
            background:
                linear-gradient(
                    145deg,
                    rgba(84, 166, 255, 0.26),
                    rgba(46, 230, 166, 0.09)
                );
            box-shadow:
                0 18px 45px rgba(0, 0, 0, 0.27);
            font-size: 28px;
        }

        h1 {
            margin: 0;
            font-size: clamp(28px, 4vw, 44px);
            letter-spacing: -1.6px;
        }

        .subtitle {
            margin: 7px 0 0;
            color: var(--muted);
            font-size: 16px;
        }

        .system-status {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 11px 16px;
            border: 1px solid rgba(46, 230, 166, 0.32);
            border-radius: 999px;
            background: rgba(46, 230, 166, 0.08);
            color: var(--green);
            font-weight: 700;
            white-space: nowrap;
        }

        .status-dot {
            width: 9px;
            height: 9px;
            border-radius: 50%;
            background: currentColor;
            box-shadow: 0 0 18px currentColor;
        }

        .hero-grid {
            display: grid;
            grid-template-columns: 1.3fr 0.7fr;
            gap: 20px;
            margin-bottom: 20px;
        }

        .panel {
            border: 1px solid var(--border);
            border-radius: 22px;
            background:
                linear-gradient(
                    145deg,
                    rgba(19, 36, 58, 0.94),
                    rgba(13, 27, 45, 0.96)
                );
            box-shadow:
                0 22px 55px rgba(0, 0, 0, 0.22);
        }

        .health-panel {
            min-height: 290px;
            padding: 30px;
            display: grid;
            grid-template-columns: 1fr 0.85fr;
            align-items: center;
            gap: 28px;
        }

        .eyebrow {
            color: var(--blue);
            text-transform: uppercase;
            letter-spacing: 2px;
            font-size: 12px;
            font-weight: 800;
        }

        .health-score {
            margin: 14px 0 2px;
            font-size: clamp(64px, 9vw, 104px);
            line-height: 0.95;
            letter-spacing: -6px;
            font-weight: 800;
        }

        .health-score span {
            color: var(--muted);
            font-size: 28px;
            letter-spacing: -1px;
        }

        .health-grade {
            color: var(--green);
            font-size: 21px;
            font-weight: 800;
            margin-top: 13px;
        }

        .health-description {
            color: var(--muted);
            max-width: 610px;
            line-height: 1.6;
            margin-top: 13px;
        }

        .score-ring {
            width: 190px;
            height: 190px;
            margin: auto;
            border-radius: 50%;
            display: grid;
            place-items: center;
            background:
                conic-gradient(
                    var(--green) 0deg 340deg,
                    rgba(255, 255, 255, 0.07) 340deg
                );
            position: relative;
        }

        .score-ring::after {
            content: "";
            position: absolute;
            inset: 16px;
            border-radius: 50%;
            background: var(--surface);
            border: 1px solid var(--border);
        }

        .score-ring-content {
            position: relative;
            z-index: 2;
            text-align: center;
        }

        .score-ring-value {
            font-size: 42px;
            font-weight: 800;
        }


        #ring-value[data-score-state="unavailable"] {
            font-size: 19px;
            line-height: 1.4;
            letter-spacing: normal;
        }

        #health-score[data-score-state="unavailable"] {
            font-size: 24px;
            letter-spacing: normal;
        }

        .score-ring-label {
            color: var(--muted);
            font-size: 13px;
        }

        .summary-panel {
            padding: 26px;
        }

        .panel-title {
            margin: 0 0 22px;
            font-size: 18px;
        }

        .summary-row {
            display: flex;
            justify-content: space-between;
            gap: 20px;
            padding: 16px 0;
            border-bottom: 1px solid rgba(32, 55, 84, 0.72);
        }

        .summary-row:last-child {
            border-bottom: 0;
        }

        .summary-label {
            color: var(--muted);
        }

        .summary-value {
            font-weight: 800;
        }

        .green {
            color: var(--green);
        }

        .yellow {
            color: var(--yellow);
        }

        .blue {
            color: var(--blue);
        }

        .cards {
            display: grid;
            grid-template-columns:
                repeat(4, minmax(0, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }

        .metric-card {
            padding: 24px;
            min-height: 205px;
            position: relative;
            overflow: hidden;
        }

        .metric-card::after {
            content: "";
            position: absolute;
            width: 115px;
            height: 115px;
            right: -42px;
            bottom: -52px;
            border-radius: 50%;
            background: currentColor;
            opacity: 0.06;
        }

        .metric-icon {
            font-size: 28px;
        }

        .metric-name {
            color: var(--muted);
            margin-top: 24px;
            font-size: 14px;
        }

        .metric-value {
            font-size: 37px;
            font-weight: 800;
            margin-top: 6px;
            letter-spacing: -1.5px;
        }

        .metric-status {
            margin-top: 12px;
            font-size: 13px;
            font-weight: 800;
        }

        .progress {
            width: 100%;
            height: 7px;
            margin-top: 20px;
            overflow: hidden;
            border-radius: 999px;
            background: rgba(255, 255, 255, 0.07);
        }

        .progress-value {
            height: 100%;
            border-radius: inherit;
            background: currentColor;
            transition: width 0.5s ease;
        }

        .details-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
        }

        .details-panel {
            padding: 26px;
        }

        .capability-grid {
            display: grid;
            grid-template-columns:
                repeat(2, minmax(0, 1fr));
            gap: 12px;
        }

        .capability {
            padding: 14px 15px;
            border: 1px solid var(--border);
            border-radius: 14px;
            background: rgba(7, 17, 31, 0.33);
            color: #c7d7e8;
            font-size: 14px;
        }

        .capability::before {
            content: "✓";
            color: var(--green);
            margin-right: 8px;
            font-weight: 900;
        }

        .notification {
            padding: 17px;
            margin-top: 12px;
            border: 1px solid var(--border);
            border-radius: 16px;
            background: rgba(7, 17, 31, 0.36);
        }

        .notification-title {
            font-weight: 800;
        }

        .notification-meta {
            color: var(--muted);
            font-size: 13px;
            margin-top: 7px;
        }

        .footer {
            text-align: center;
            color: var(--muted);
            margin-top: 34px;
            font-size: 13px;
        }

        .loading {
            opacity: 0.55;
        }

        @media (max-width: 1050px) {
            .hero-grid,
            .details-grid {
                grid-template-columns: 1fr;
            }

            .cards {
                grid-template-columns:
                    repeat(2, minmax(0, 1fr));
            }
        }

        @media (max-width: 680px) {
            .container {
                width: min(100% - 24px, 1480px);
                padding-top: 24px;
            }

            .header {
                flex-direction: column;
            }

            .health-panel {
                grid-template-columns: 1fr;
            }

            .cards,
            .capability-grid {
                grid-template-columns: 1fr;
            }
        }

        #monitoring-panel table {
            border-collapse: collapse;
            border-spacing: 0;
            min-width: 700px;
        }
        #monitoring-panel caption {
            text-align: left;
            color: #a9bed1;
            padding: 12px 0;
        }
        #monitoring-panel th,
        #monitoring-panel td {
            padding: 14px 12px;
            border-bottom: 1px solid #2a4057;
        }
        #monitoring-panel th {
            color: #a9bed1;
            font-size: 0.9rem;
        }
        #monitoring-refresh {
            background: #86c7ff;
            color: #081322;
            border: 1px solid #86c7ff;
            border-radius: 10px;
            font: inherit;
        }
        #monitoring-refresh:hover {
            background: #b0daff;
        }
        #monitoring-refresh:focus-visible {
            outline: 3px solid #ffffff;
            outline-offset: 3px;
        }
        #monitoring-refresh:disabled {
            opacity: 0.6;
            cursor: wait;
        }
        #monitoring-checked {
            color: #a9bed1;
        }

    </style>
</head>

<body data-dashboard-ready="false">
    <main class="container">
        <header class="header">
            <div class="brand">
                <div class="logo">⚡</div>

                <div>
                    <h1>NetPulse</h1>

                    <p class="subtitle">
                        Network Observability & Quality of Experience Platform
                    </p>
                </div>
            </div>

            <div
                class="system-status"
                id="api-status"
            >
                <span class="status-dot"></span>
                Connecting to NetPulse
            </div>
        </header>

        <nav aria-label="Traffic navigation">
            <a href="/portfolio/traffic" style="color: #86c7ff;">
                Interface Traffic &rarr;
            </a>
        </nav>

        <section class="panel" id="monitoring-panel"
                 aria-labelledby="monitoring-title"
                 style="padding: 24px; margin: 20px 0;">
            <h2 class="panel-title" id="monitoring-title">Monitoring health</h2>
            <p id="monitoring-api">API availability: checking</p>
            <p id="monitoring-summary" role="status" aria-live="polite">
                Checking collection tasks
            </p>
            <button type="button" id="monitoring-refresh"
                    style="padding: 10px 16px; cursor: pointer;">
                Refresh monitoring
            </button>
            <div style="overflow-x: auto; margin-top: 16px;">
                <table style="width: 100%; text-align: left; border-spacing: 12px;">
                    <caption>Latest collection task executions</caption>
                    <thead>
                        <tr>
                            <th scope="col">Task</th>
                            <th scope="col">Health</th>
                            <th scope="col">Last started</th>
                            <th scope="col">Devices: success / attempted</th>
                            <th scope="col">Failed devices</th>
                        </tr>
                    </thead>
                    <tbody id="monitoring-rows"></tbody>
                </table>
            </div>
            <p id="monitoring-checked">No monitoring check completed yet.</p>
            <p>
                Results describe collection tasks. An offline ping is a valid
                measurement. Refresh reads stored states without triggering
                collection. Status is evaluated at each refresh.
            </p>
        </section>


        <div style="margin: 16px 0;">
            <label for="overview-device">Score device ID</label>
            <input id="overview-device" type="number" min="1" step="1"
                   placeholder="Automatic"
                   aria-describedby="overview-device-help"
                   style="width: 160px; max-width: 100%; padding: 10px;
                          margin: 8px; border-radius: 10px;
                          background: #081322; color: #eaf5ff;
                          border: 1px solid #496178; font: inherit;">
            <button type="button" id="overview-refresh"
                    style="padding: 10px 16px; border-radius: 10px;
                           background: #86c7ff; color: #081322;
                           border: 1px solid #86c7ff; font: inherit;
                           cursor: pointer;">
                Refresh overview
            </button>
            <p id="overview-device-help">
                Enter a device ID and press Refresh overview.
                Leave blank to select automatically on each refresh.
                This selection applies to the four scores; SLA uses its
                separate historical query.
            </p>
            <p id="overview-device-status" role="status" aria-live="polite"></p>
            <p>Unavailable cards have no usable result from the latest request.</p>
        </div>
        <section class="hero-grid">
            <article class="panel health-panel">
                <div>
                    <div class="eyebrow">
                        Network Intelligence
                    </div>

                    <div class="health-score">
                        <span id="health-score">--</span>
                        <span>/100</span>
                    </div>

                    <div
                        class="health-grade"
                        id="health-grade"
                    >
                        Calculating network health
                    </div>

                    <p
                        class="health-description"
                        id="health-recommendation"
                    >
                        Collecting latency, jitter, packet loss and
                        stability signals.
                    </p>
                </div>

                <div
                    class="score-ring"
                    id="health-ring"
                >
                    <div class="score-ring-content">
                        <div
                            class="score-ring-value"
                            id="ring-value"
                        >
                            --
                        </div>

                        <div class="score-ring-label">
                            Health Score
                        </div>
                    </div>
                </div>
            </article>

            <article class="panel summary-panel">
                <h2 class="panel-title">
                    Operational Summary
                </h2>

                <div class="summary-row">
                    <span class="summary-label">
                        SLA status
                    </span>

                    <span
                        class="summary-value green"
                        id="sla-status"
                    >
                        Loading
                    </span>
                </div>

                <div class="summary-row">
                    <span class="summary-label">
                        SLA compliance
                    </span>

                    <span
                        class="summary-value"
                        id="sla-compliance"
                    >
                        --
                    </span>
                </div>

                <div class="summary-row">
                    <span class="summary-label">
                        Primary bottleneck
                    </span>

                    <span
                        class="summary-value yellow"
                        id="bottleneck"
                    >
                        --
                    </span>
                </div>

                <div class="summary-row">
                    <span class="summary-label">
                        Notification channel
                    </span>

                    <span class="summary-value blue">
                        Telegram
                    </span>
                </div>
            </article>
        </section>

        <section class="cards">
            <article class="panel metric-card blue">
                <div class="metric-icon">🎮</div>

                <div class="metric-name">
                    Gaming Experience
                </div>

                <div
                    class="metric-value"
                    id="gaming-score"
                >
                    --
                </div>

                <div
                    class="metric-status"
                    id="gaming-status"
                >
                    Loading
                </div>

                <div class="progress">
                    <div
                        class="progress-value"
                        id="gaming-progress"
                        style="width: 0%"
                    ></div>
                </div>
            </article>

            <article class="panel metric-card green">
                <div class="metric-icon">📺</div>

                <div class="metric-name">
                    Streaming Experience
                </div>

                <div
                    class="metric-value"
                    id="streaming-score"
                >
                    --
                </div>

                <div
                    class="metric-status"
                    id="streaming-status"
                >
                    Loading
                </div>

                <div class="progress">
                    <div
                        class="progress-value"
                        id="streaming-progress"
                        style="width: 0%"
                    ></div>
                </div>
            </article>

            <article class="panel metric-card purple">
                <div class="metric-icon">📞</div>

                <div class="metric-name">
                    Video Call Experience
                </div>

                <div
                    class="metric-value"
                    id="video-score"
                >
                    --
                </div>

                <div
                    class="metric-status"
                    id="video-status"
                >
                    Loading
                </div>

                <div class="progress">
                    <div
                        class="progress-value"
                        id="video-progress"
                        style="width: 0%"
                    ></div>
                </div>
            </article>

            <article class="panel metric-card yellow">
                <div class="metric-icon">📈</div>

                <div class="metric-name">
                    SLA Compliance
                </div>

                <div
                    class="metric-value"
                    id="sla-card-score"
                >
                    --
                </div>

                <div
                    class="metric-status"
                    id="sla-card-status"
                >
                    Loading
                </div>

                <div class="progress">
                    <div
                        class="progress-value"
                        id="sla-progress"
                        style="width: 0%"
                    ></div>
                </div>
            </article>
        </section>

        <section class="details-grid">
            <article class="panel details-panel">
                <h2 class="panel-title">
                    Platform Capabilities
                </h2>

                <div class="capability-grid">
                    <div class="capability">
                        JWT Authentication and RBAC
                    </div>

                    <div class="capability">
                        Device Monitoring
                    </div>

                    <div class="capability">
                        Latency Intelligence
                    </div>

                    <div class="capability">
                        Jitter Intelligence
                    </div>

                    <div class="capability">
                        Packet Loss Detection
                    </div>

                    <div class="capability">
                        Predictive Alerts
                    </div>

                    <div class="capability">
                        Network Risk Index
                    </div>

                    <div class="capability">
                        SLA Intelligence
                    </div>

                    <div class="capability">
                        QoE Experience Profiles
                    </div>

                    <div class="capability">
                        Telegram Notifications
                    </div>

                    <div class="capability">
                        GitHub Actions CI
                    </div>

                    <div class="capability">
                        CodeQL Security Analysis
                    </div>
                </div>
            </article>

            <article class="panel details-panel">
                <h2 class="panel-title">
                    Recent Notifications
                </h2>

                <div id="notifications">
                    <div class="notification">
                        <div class="notification-title">
                            Loading notification history
                        </div>

                        <div class="notification-meta">
                            Connecting to the notification service
                        </div>
                    </div>
                </div>
            </article>
        </section>

        <footer class="footer">
            NetPulse · FastAPI · PostgreSQL · Docker · Prometheus ·
            GitHub Actions
        </footer>
    </main>

    <script>

        function validScore(value) {
            return typeof value === "number"
                && Number.isFinite(value)
                && value >= 0 && value <= 100;
        }

        function scoreProvenance(id, data) {
            const score = document.getElementById(id);
            let detail = document.getElementById(id + "-quality");
            if (!detail) {
                detail = document.createElement("p");
                detail.id = id + "-quality";
                detail.style.fontSize = "0.85rem";
                detail.style.color = "#a9bed1";
                detail.style.lineHeight = "1.5";
                const anchor = id === "health-score"
                    ? score.closest(".health-score") : score;
                detail.style.letterSpacing = "normal";
                detail.style.fontWeight = "400";
                anchor.insertAdjacentElement("afterend", detail);
            }
            const quality = data?.data_quality;
            if (!quality) {
                detail.textContent = "Measurement details unavailable.";
                return;
            }
            const labels = {
                READY: "Recent complete measurements",
                NO_DATA: "No measurements available",
                STALE: "Measurements are too old",
                FUTURE_TIMESTAMP: "Measurement timestamp is in the future",
                INCOMPLETE: "Latest measurement is incomplete or invalid",
                INSUFFICIENT_SAMPLES: "Waiting for enough complete measurements"
            };
            const device = Number.isInteger(quality.device_id)
                ? "Device #" + quality.device_id : "No device selected";
            const timestamp = quality.latest_sample_at
                ? new Date(quality.latest_sample_at) : null;
            const collected = timestamp && Number.isFinite(timestamp.getTime())
                ? timestamp.toLocaleString() : "No sample timestamp";
            detail.textContent = [
                device,
                labels[quality.status] || "Unknown data quality",
                collected,
                quality.complete_samples + " complete samples in "
                    + quality.window_seconds + " s"
            ].join(" | ");
        }

        function validOverview(url, data) {
            if (url === "/notifications/history") {
                return Array.isArray(data);
            }
            if (!data || typeof data !== "object" || Array.isArray(data)) {
                return false;
            }
            const fields = {
                "/analytics/health-score": "health_score",
                "/gaming/experience": "gaming_score",
                "/streaming/experience": "streaming_score",
                "/video-calls/experience": "video_call_score",
                "/analytics/sla": "overall_compliance_percent"
            };
            if (!Object.hasOwn(fields, url)) return false;
            if (url !== "/analytics/sla" && data.available === false) {
                const reasons = [
                    "NO_DATA", "STALE", "FUTURE_TIMESTAMP",
                    "INCOMPLETE", "INSUFFICIENT_SAMPLES"
                ];
                return data[fields[url]] === null
                    && reasons.includes(data.data_quality?.status);
            }
            if (url !== "/analytics/sla"
                && data.data_quality
                && (data.available !== true
                    || data.data_quality.status !== "READY")) {
                return false;
            }
            return validScore(data[fields[url]]);
        }

        async function requestJson(url, deviceId = null) {
            const requestUrl = Number.isInteger(deviceId) && deviceId > 0
                ? url + "?device_id=" + deviceId : url;
            const controller = new AbortController();
            const timer = setTimeout(() => controller.abort(), 8000);
            try {
                const response = await fetch(requestUrl, {
                    signal: controller.signal,
                    cache: "no-store"
                });
                if (!response.ok) return null;
                const data = await response.json();
                return validOverview(url, data) ? data : null;
            } catch {
                return null;
            } finally {
                clearTimeout(timer);
            }
        }

        function unavailable(ids, progressId) {
            for (const id of ids) {
                setText(id, "Unavailable");
            }
            if (progressId) setProgress(progressId, 0);
        }

        function setText(
            id,
            value
        ) {
            const element = document.getElementById(id);

            if (element) {
                element.textContent = value;
            }
        }

        function setProgress(
            id,
            value
        ) {
            const safeValue = Math.max(
                0,
                Math.min(100, Number(value) || 0)
            );

            const element = document.getElementById(id);

            if (element) {
                element.style.width = `${safeValue}%`;
            }
        }

        function scoreAppearance(data, field, ids, progressId = null) {
            const missing = data === null || data.available === false;
            const score = missing ? null : data[field];
            const color = missing ? "var(--muted)"
                : score >= 80 ? "var(--green)"
                : score >= 60 ? "#f8ca62" : "#ff8585";
            for (const id of ids) {
                const element = document.getElementById(id);
                element.style.color = color;
                element.dataset.scoreState = missing ? "unavailable"
                    : score >= 80 ? "good"
                    : score >= 60 ? "warning" : "poor";
            }
            if (progressId) {
                document.getElementById(progressId).style.background = color;
            }
            return color;
        }

        function updateHealth(data) {
            const scoreColor = scoreAppearance(
                data, "health_score",
                ["health-score", "ring-value", "health-grade"]
            );
            document.querySelector(".health-score span:last-child").hidden =
                data === null || data.available === false;
            scoreProvenance("health-score", data);

            if (data === null || data.available === false) {
                unavailable([
                    "health-score", "ring-value", "health-grade",
                    "health-recommendation", "bottleneck"
                ]);
                document.getElementById("health-ring").style.background =
                    "rgba(255, 255, 255, 0.07)";
                return;
            }

            const score = data.health_score ?? 0;

            setText("health-score", score);
            setText("ring-value", score);
            setText(
                "health-grade",
                `Grade ${data.grade ?? "UNKNOWN"}`
            );
            setText(
                "health-recommendation",
                data.recommendation
                    ?? "No recommendation available."
            );
            setText(
                "bottleneck",
                data.bottleneck ?? "none"
            );

            const degrees = Math.round(
                score * 3.6
            );

            const ring = document.getElementById(
                "health-ring"
            );

            ring.style.background = `
                conic-gradient(
                    ${scoreColor} 0deg ${degrees}deg,
                    rgba(255, 255, 255, 0.07)
                    ${degrees}deg
                )
            `;
        }

        function updateGaming(data) {
            scoreAppearance(
                data, "gaming_score",
                ["gaming-score", "gaming-status"], "gaming-progress"
            );
            scoreProvenance("gaming-score", data);

            if (data === null || data.available === false) {
                unavailable(["gaming-score", "gaming-status"], "gaming-progress");
                return;
            }

            const score = data.gaming_score ?? 0;

            setText("gaming-score", `${score}/100`);

            setText(
                "gaming-status",
                data.competitive_ready
                    ? "Competitive gaming ready"
                    : "Casual gaming recommended"
            );

            setProgress(
                "gaming-progress",
                score
            );
        }

        function updateStreaming(data) {
            scoreAppearance(
                data, "streaming_score",
                ["streaming-score", "streaming-status"], "streaming-progress"
            );
            scoreProvenance("streaming-score", data);

            if (data === null || data.available === false) {
                unavailable(
                    ["streaming-score", "streaming-status"], "streaming-progress"
                );
                return;
            }

            const score = data.streaming_score ?? 0;

            setText(
                "streaming-score",
                `${score}/100`
            );

            setText(
                "streaming-status",
                `${data.quality ?? "UNKNOWN"} · ${
                    data.recommended_resolution ?? "Unknown"
                }`
            );

            setProgress(
                "streaming-progress",
                score
            );
        }

        function updateVideo(data) {
            scoreAppearance(
                data, "video_call_score",
                ["video-score", "video-status"], "video-progress"
            );
            scoreProvenance("video-score", data);

            if (data === null || data.available === false) {
                unavailable(["video-score", "video-status"], "video-progress");
                return;
            }

            const score = data.video_call_score ?? 0;

            setText(
                "video-score",
                `${score}/100`
            );

            setText(
                "video-status",
                data.zoom_ready
                    ? "HD conferencing ready"
                    : "Quality degradation possible"
            );

            setProgress(
                "video-progress",
                score
            );
        }

        function updateSla(data) {

            if (data === null) {
                unavailable([
                    "sla-status", "sla-compliance",
                    "sla-card-score", "sla-card-status"
                ], "sla-progress");
                document.getElementById("sla-status").classList.remove("green");
                return;
            }
            document.getElementById("sla-status").classList.toggle(
                "green", data.status === "PASS"
            );

            const compliance =
                data.overall_compliance_percent ?? 0;

            setText(
                "sla-status",
                data.status ?? "UNKNOWN"
            );

            setText(
                "sla-compliance",
                `${compliance}%`
            );

            setText(
                "sla-card-score",
                `${compliance}%`
            );

            setText(
                "sla-card-status",
                data.status ?? "UNKNOWN"
            );

            setProgress(
                "sla-progress",
                compliance
            );
        }

        function updateNotifications(items) {
            if (items === null) {
                document.getElementById("notifications").textContent =
                    "Notification history unavailable.";
                return;
            }

            const container = document.getElementById(
                "notifications"
            );

            if (
                !Array.isArray(items)
                || items.length === 0
            ) {
                container.innerHTML = `
                    <div class="notification">
                        <div class="notification-title">
                            No notifications recorded
                        </div>

                        <div class="notification-meta">
                            NetPulse will display recent alerts here.
                        </div>
                    </div>
                `;

                return;
            }

            container.innerHTML = items
                .slice(0, 4)
                .map(
                    item => `
                        <div class="notification">
                            <div class="notification-title">
                                ${item.title}
                            </div>

                            <div class="notification-meta">
                                ${item.provider}
                                ·
                                ${item.status}
                            </div>
                        </div>
                    `
                )
                .join("");
        }

        async function loadDashboard() {
            const refreshButton = document.getElementById("overview-refresh");
            if (refreshButton.disabled) return;
            const selector = document.getElementById("overview-device");
            if (!selector.reportValidity()) return;
            const value = selector.value.trim();
            const requestedDevice = value === "" ? null : Number(value);
            if (requestedDevice !== null
                && (!Number.isSafeInteger(requestedDevice)
                    || requestedDevice < 1)) {
                setText(
                    "overview-device-status",
                    "Enter a positive integer device ID."
                );
                return;
            }
            refreshButton.disabled = true;
            selector.disabled = true;
            setText("overview-device-status", requestedDevice === null
                ? "Selecting a device automatically..."
                : "Loading device #" + requestedDevice + "...");
            setText("api-status", "Loading overview");

            const healthResult = await requestJson(
                "/analytics/health-score", requestedDevice
            );
            const deviceId = requestedDevice
                ?? healthResult?.data_quality?.device_id;
            const [
                gamingResult, streamingResult, videoResult, sla, notifications
            ] = await Promise.all([
                requestJson("/gaming/experience", deviceId),
                requestJson("/streaming/experience", deviceId),
                requestJson("/video-calls/experience", deviceId),
                requestJson("/analytics/sla"),
                requestJson("/notifications/history")
            ]);

            const results = [
                healthResult, gamingResult, streamingResult, videoResult
            ];
            const selectedDevice = requestedDevice ?? results
                .map(item => item?.data_quality?.device_id)
                .find(value => Number.isInteger(value) && value > 0);
            function matchingDevice(data) {
                if (!data || selectedDevice === undefined) return data;
                return data.data_quality?.device_id === selectedDevice
                    ? data : null;
            }
            const health = matchingDevice(healthResult);
            const gaming = matchingDevice(gamingResult);
            const streaming = matchingDevice(streamingResult);
            const video = matchingDevice(videoResult);

            updateHealth(health);
            updateGaming(gaming);
            updateStreaming(streaming);
            updateVideo(video);
            updateSla(sla);
            updateNotifications(notifications);

            const apiStatus = document.getElementById(
                "api-status"
            );

            const complete = [
                health, gaming, streaming, video, sla, notifications
            ].every(value =>
                value !== null && value.available !== false
            );
            apiStatus.textContent = complete
                ? "Overview loaded" : "Overview incomplete";
            apiStatus.style.color = complete ? "#cfe5f5" : "#f8ca62";
            refreshButton.disabled = false;
            selector.disabled = false;
            setText("overview-device-status",
                selectedDevice === undefined
                    ? "No score device could be identified."
                    : "Scores requested for device #" + selectedDevice
                        + (requestedDevice === null
                            ? " (automatic selection)." : " (fixed selection).")
            );

            document.body.dataset.dashboardReady = "true";
        }

        document.getElementById("overview-refresh").addEventListener(
            "click", () => loadDashboard()
        );

        loadDashboard()
            .catch(error => {
                console.error(
                    "Dashboard loading failed:",
                    error
                );

                const apiStatus = document.getElementById(
                    "api-status"
                );

                apiStatus.innerHTML = `
                    <span class="status-dot"></span>
                    Overview unavailable
                `;
            })
            .finally(() => {
                document.body.dataset.dashboardReady = "true";
            });
    </script>

    <script>
    (() => {
        const labels = {
            monitor_devices: "Device ping",
            collect_snmp_system_snapshots: "SNMP system",
            collect_snmp_interface_samples: "SNMP interfaces"
        };
        const healthLabels = {
            healthy: "Healthy",
            partial: "Partial collection",
            failed: "Failed",
            stale: "Overdue",
            stuck: "Running too long",
            never_run: "Not yet run",
            clock_error: "Clock error",
            running: "Running: outcome pending",
            idle: "Idle: no devices",
            invalid: "Invalid state"
        };
        const summaryLabels = {
            healthy: "Collection tasks healthy",
            degraded: "Collection needs attention",
            running: "Collection running: outcome pending",
            idle: "Collection idle: no devices"
        };
        const rows = document.getElementById("monitoring-rows");
        const summary = document.getElementById("monitoring-summary");
        const button = document.getElementById("monitoring-refresh");
        const checked = document.getElementById("monitoring-checked");

        async function probe(url) {
            const controller = new AbortController();
            const timer = setTimeout(() => controller.abort(), 8000);
            try {
                const response = await fetch(url, {
                    signal: controller.signal,
                    cache: "no-store"
                });
                if (response.status !== 200 && response.status !== 503) {
                    throw new Error("Unexpected health response");
                }
                return {status: response.status, data: await response.json()};
            } finally {
                clearTimeout(timer);
            }
        }

        function dateText(value) {
            if (!value) return "Not yet run";
            const date = new Date(value);
            return Number.isNaN(date.getTime())
                ? "Unknown timestamp" : date.toLocaleString();
        }

        function countText(value) {
            return Number.isInteger(value) && value >= 0 ? String(value) : "?";
        }

        async function updateApi() {
            const element = document.getElementById("monitoring-api");
            try {
                const result = await probe("/health/ready");
                element.textContent =
                    result.status === 200 && result.data.status === "ready"
                        ? "API availability: ready"
                        : "API availability: not ready";
            } catch {
                element.textContent = "API availability: unavailable";
            }
        }

        async function updateCollection() {
            try {
                const result = await probe("/health/monitoring");
                const data = result.data;
                if (data.status === "unavailable") {
                    throw new Error("Monitoring unavailable");
                }
                if (!Object.hasOwn(summaryLabels, data.status)
                    || !Array.isArray(data.tasks)
                    || data.tasks.length !== 3
                    || new Set(data.tasks.map(task => task.task_name)).size !== 3
                    || data.tasks.some(task =>
                        !Object.hasOwn(labels, task.task_name)
                        || !Object.hasOwn(healthLabels, task.health))) {
                    throw new Error("Invalid monitoring response");
                }

                rows.replaceChildren();
                for (const task of data.tasks) {
                    const row = document.createElement("tr");
                    const values = [
                        labels[task.task_name],
                        healthLabels[task.health],
                        dateText(task.started_at),
                        countText(task.succeeded_count) + " / "
                            + countText(task.attempted_count),
                        countText(task.failed_count)
                    ];
                    for (const value of values) {
                        const cell = document.createElement("td");
                        cell.textContent = value;
                        row.appendChild(cell);
                    }
                    rows.appendChild(row);
                }
                summary.textContent = summaryLabels[data.status];
                summary.style.color = data.status === "degraded"
                    ? "#f8ca62" : "#cfe5f5";
                checked.textContent =
                    "Server check: " + dateText(data.checked_at)
                    + ". Refresh to re-evaluate.";
            } catch {
                rows.replaceChildren();
                summary.textContent =
                    "Monitoring status unavailable. Please retry.";
                summary.style.color = "#f8ca62";
                checked.textContent =
                    "No current monitoring result. Previous rows cleared.";
            }
        }

        async function refresh() {
            if (button.disabled) return;
            button.disabled = true;
            summary.textContent = "Checking collection tasks";
            try {
                await Promise.all([updateApi(), updateCollection()]);
            } finally {
                button.disabled = false;
            }
        }

        button.addEventListener("click", refresh);
        refresh();
    })();
    </script>

</body>
</html>
"""
