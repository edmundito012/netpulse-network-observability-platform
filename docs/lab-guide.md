# NetPulse Real-Device Laboratory

This guide describes how to run NetPulse as a reproducible local network
observability laboratory using Docker Compose and authorized real devices.

## Laboratory topology

The basic laboratory contains:

- a Windows computer running Docker Desktop;
- a domestic router;
- one or more Wi-Fi or Ethernet devices;
- the NetPulse backend;
- a dedicated PostgreSQL laboratory database.

All monitored devices must be reachable from the computer running NetPulse.

## Safety boundaries

Only monitor devices and networks that you own or are authorized to test.
Do not expose the router administration interface, PostgreSQL, Swagger, or
the development API to the public internet. Never commit `.env` files,
passwords, secret keys, public IP addresses, or device MAC addresses.

## Requirements

- Windows PowerShell 5.1 or PowerShell 7
- Docker Desktop with Docker Compose
- Git
- a configured `.env` file
- devices connected to the same local network
- DHCP reservations or otherwise stable private IP addresses

Verify the local tooling:

```powershell
docker version
docker compose version
docker compose config --services
```

The expected services are `postgres` and `backend`.

## Environment configuration

Create `.env` from `.env.example` when necessary. Configure a dedicated
database, for example `netpulse_lab`. The database name selected through
`-DatabaseName` must match the final database name in `DATABASE_URL`.

Do not reuse the test database for persistent real-device measurements.

## Start the laboratory

From the repository root:

```powershell
.\scripts\lab-start.ps1
```

Skip the backend image rebuild when it is already current:

```powershell
.\scripts\lab-start.ps1 -NoBuild
```

The start script validates Docker, Compose, and `DATABASE_URL`; starts
PostgreSQL; creates the selected database when needed; starts the backend;
and waits for its health check.

Useful endpoints:

- Swagger: http://localhost:8000/docs
- Portfolio: http://localhost:8000/portfolio
- Readiness: http://localhost:8000/health/ready

## Prepare real devices

Use the router administration interface to create a DHCP reservation for
each laboratory device. This prevents its private IP address from changing.
Keep every MAC address private.

Reconnect the device after reserving its address and verify reachability:

```powershell
ping.exe -n 4 DEVICE_IP
```

Replace `DEVICE_IP` with the device's reserved private address.

## Register devices

Open Swagger at http://localhost:8000/docs, authenticate with a laboratory
account, and register each authorized device through the device API. Use a
descriptive name, reserved private IP address, device type, and location.

## Inspect status and measurements

```powershell
.\scripts\lab-status.ps1
.\scripts\lab-status.ps1 -MetricLimit 10
```

The report includes service health, backend readiness, registered devices,
recent latency, packet loss, jitter, and active alerts.

To inspect metrics directly:

```powershell
docker compose exec postgres `
    psql -U netpulse -d netpulse_lab -tA `
    -F " | " `
    -c "SELECT id, status, response_time_ms, packet_loss_percent, jitter_ms, checked_at FROM device_metrics WHERE device_id = DEVICE_ID ORDER BY id DESC LIMIT 10;"
```

Replace `DEVICE_ID` with the registered device identifier.

## Validate outage and recovery

NetPulse confirms status transitions over consecutive monitoring cycles to
avoid incidents caused by a single missed response.

1. Confirm that the test device is `ONLINE`.
2. Disconnect only that device from Wi-Fi.
3. Wait for the configured offline confirmation cycles.
4. Verify the `OFFLINE` status and one `DEVICE_OFFLINE` alert.
5. Reconnect the device.
6. Wait for the configured online confirmation cycles.
7. Verify the `ONLINE` status and resolution of the availability alert.
8. Confirm that no alert remains active after full recovery.

Do not disconnect the router or the computer running Docker during the test.
Some mobile devices stop answering while asleep, so keep the test device
awake during controlled validation.

## Inspect alerts and events

```powershell
docker compose exec postgres `
    psql -U netpulse -d netpulse_lab -tA `
    -F " | " `
    -c "SELECT id, device_id, alert_type, severity, status, message FROM alerts WHERE status IN ('OPEN', 'ACKNOWLEDGED') ORDER BY id;"
```

```powershell
docker compose exec postgres `
    psql -U netpulse -d netpulse_lab -tA `
    -F " | " `
    -c "SELECT id, device_id, event_type, message, created_at FROM device_events ORDER BY id DESC LIMIT 20;"
```

## Stop the laboratory

Stop the containers while retaining them:

```powershell
.\scripts\lab-stop.ps1
```

Remove containers and the Compose network while preserving database data:

```powershell
.\scripts\lab-stop.ps1 -RemoveContainers
```

Do not run `docker compose down -v` unless permanent deletion of the
laboratory database is intentional.

## Troubleshooting

Inspect backend logs when it does not become healthy:

```powershell
docker compose logs backend --tail 200
docker compose ps
```

If `DATABASE_URL` does not target the selected database, update `.env` so
its final database name matches `-DatabaseName` and start again.

If a device does not answer ping, confirm that it is powered on, connected
to the same network, using its reserved address, and allowed to answer ICMP.

SNMP is optional for this laboratory. Domestic routers and mobile devices
may not expose it; ping, latency, loss, jitter, availability, and recovery
can still be validated.

## Evidence checklist

A completed run should demonstrate:

- healthy Docker services and backend readiness;
- real router and device reachability;
- persisted latency, loss, and jitter measurements;
- confirmed offline and online transitions;
- deduplicated availability alerts;
- independent packet-loss alert resolution;
- device event history;
- no active alerts after full recovery.

## SNMP simulation laboratory

The laboratory start script also starts a Net-SNMP agent through the
Docker Compose `lab` profile.

The simulator uses:

- private Docker subnet: `172.30.250.0/24`;
- fixed simulator address: `172.30.250.10`;
- SNMP UDP port: `1161`;
- read-only laboratory community: `public`;
- host port binding: `127.0.0.1:1161/udp`.

The backend joins the simulator network and queries the agent directly.
The published UDP port is accessible only from the host computer.

The subnet must not overlap an existing Docker network, local network,
or VPN route. If it does, update the subnet, simulator address, and
community source restriction together before starting the laboratory.

### Register the simulator

Authenticate as an ADMIN or OPERATOR and use `POST /devices/` with:

    {
      "name": "SNMP laboratory simulator",
      "ip_address": "172.30.250.10",
      "hostname": "snmp-simulator",
      "device_type": "SIMULATOR",
      "location": "Docker laboratory"
    }

Register the simulator once. Its device identifier is assigned by the API
and must not be assumed to be the same across installations.

### Collected system information

The current collector reads these scalar OIDs:

| Field | OID |
| --- | --- |
| sysDescr | 1.3.6.1.2.1.1.1.0 |
| sysUpTime | 1.3.6.1.2.1.1.3.0 |
| sysContact | 1.3.6.1.2.1.1.4.0 |
| sysName | 1.3.6.1.2.1.1.5.0 |
| sysLocation | 1.3.6.1.2.1.1.6.0 |

The scheduler persists system snapshots and records
`SNMP_SNAPSHOT_COLLECTED` events.

Inspect them with:

    .\scripts\lab-status.ps1 -MetricLimit 3

The simulator uptime increases while its agent is running and resets
when the agent restarts. Previously collected snapshots remain stored
in PostgreSQL.

This laboratory validates SNMP system information and interface counter
collection. The status report also calculates interface traffic rates.

### Inspect simulator health

    docker compose --profile lab ps
    docker compose --profile lab logs snmp-simulator --tail 50

Stopping the laboratory stops all four services. Removing containers
preserves PostgreSQL data but recreates the SNMP agent on the next start.

## SNMP interface samples

The scheduler discovers interfaces through IF-MIB and collects:

- interface index and description;
- interface name, falling back to the description when absent;
- operational status (`1` means up and `2` means down);
- 64-bit inbound and outbound octet counters.

Collection is limited to 128 interfaces per device and eight concurrent
devices. Devices without the required Counter64 columns are skipped;
missing data is never replaced with zero.

Each device collection is saved in one transaction with a shared UTC
timestamp. A failed device collection does not block other devices.

Counters are stored as PostgreSQL `NUMERIC(20, 0)` to preserve the full
unsigned 64-bit range.

Inspect samples with:

    .\scripts\lab-status.ps1 -MetricLimit 2

The limit applies separately to each device and interface.

Stored octet values are cumulative counters. The traffic report derives
bits per second from compatible consecutive samples.

## SNMP interface traffic rates

The laboratory status report includes the latest interface traffic in
bits per second and decimal megabits per second.

    .\scripts\lab-status.ps1 -MetricLimit 2

Rates use the difference between the two latest counter samples for each
device and interface, divided by elapsed collection time.

The collector stores agent uptime and interface counter-discontinuity
metadata. It checks uptime before and after each interface collection.

A rate is unavailable when:

- there is no previous sample;
- continuity metadata is missing;
- agent uptime decreases or does not advance between samples;
- the interface discontinuity timestamp changes;
- either counter decreases;
- device identity, interface index, or interface name changes;
- timestamps are invalid or elapsed time is not positive.

Unavailable rates appear as empty fields in the PowerShell table.
Zero means that compatible samples recorded no counter increase.

Existing samples are preserved with nullable continuity metadata.
After an observed reset, two compatible samples are needed to resume rates.

Rates describe the interval ending at the displayed collection timestamp.
The report does not currently classify stale samples or guarantee detection
of every restart between polls. TimeTicks wraparound is handled
conservatively by withholding the affected rate.

The calculation preserves integer counter differences before converting
them to Decimal rates. Counter wraparound is not inferred.

## Interface traffic API

Authenticated ADMIN, OPERATOR, and VIEWER accounts can read:

    GET /devices/{device_id}/interfaces/traffic
    GET /api/v1/devices/{device_id}/interfaces/traffic

The response is a list containing the latest available sample per
interface, calculated inbound/outbound bps and Mbps, and freshness fields.

- `collected_at`: UTC sample timestamp.
- `age_seconds`: sample age, clamped to zero for future timestamps.
- `is_stale`: true when age exceeds three configured SNMP intervals.
- `timestamp_in_future`: true when the sample timestamp is ahead of API time.

At the default 60-second SNMP interval, samples become stale after
180 seconds. A sample exactly at the threshold is not stale.

Decimal rates are serialized as JSON strings to preserve precision.
Unavailable rates remain JSON null. Historical rates remain visible
when stale; consumers must inspect the freshness flags.

An existing device without interface samples returns an empty list.
A missing device returns HTTP 404. Requests without authentication return
HTTP 401, and unsupported roles return HTTP 403.

This endpoint reads stored samples and does not trigger live SNMP polling.

## Interface traffic dashboard

Open http://localhost:8000/portfolio/traffic or follow the Interface Traffic
link from the portfolio overview.

Sign in with a NetPulse ADMIN, OPERATOR, or VIEWER account, select a device,
and use Refresh to read its latest stored interface samples.

The table displays operational status, inbound and outbound Mbps, collection
time, and data freshness at the last refresh. Missing rates are displayed as
Unavailable; zero traffic remains zero. Old samples and future timestamps
are labelled explicitly.

Refresh does not trigger an SNMP collection. After an agent restart, rates
may remain unavailable until two comparable samples have been collected.

The access token is kept in page memory. Reloading or closing the page ends
the dashboard session. Sign out clears the token and displayed device data.

## Interface traffic browser tests

The dashboard browser tests run in headless Chromium with intercepted API
responses. They require no running backend, database, or real credentials.

From the repository root:

    uv run --directory backend --group e2e playwright install chromium
    uv run --directory backend --group e2e pytest browser_tests/traffic_browser.py -v

Coverage includes login, logout, device selection, refresh, zero and missing
rates, freshness flags, expired sessions, retry after server errors, safe
text rendering, and session loss after a page reload.

These tests exercise the dashboard JavaScript with simulated API responses.
HTTP API tests and laboratory checks validate the backend separately.

GitHub Actions runs them as the Backend CI / Browser tests job.
The browser test file is executed explicitly and is not collected by the
default backend test command.

## Separate API and monitoring worker

Docker Compose runs the API and monitoring scheduler in separate processes.

- backend serves HTTP and WebSocket connections.
- worker runs ping monitoring, SNMP collection, and optional correlation.
- PostgreSQL stores the monitoring results shared by both processes.
- The API refreshes its local caches from PostgreSQL and broadcasts updates
  on its own event loop.

The laboratory start script starts and checks both services. The worker
waits for the backend healthcheck, after backend startup migrations.

For local development outside Docker, apply migrations first, then run
these commands in separate terminals from the backend directory:

    uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
    uv run python -m app.worker

The worker heartbeat path currently targets Linux (/tmp). Docker is the
supported worker runtime for this laboratory.

### Health and metrics

The API readiness endpoint checks database availability. It remains ready
when the monitoring worker is stopped; it does not certify fresh monitoring.

The legacy /health field scheduler_running describes the API process and
is false in the separated deployment.

Worker metrics are available inside Docker at http://worker:9101/metrics.
This port is not published to the host. Scrape API and worker metrics as
separate Prometheus targets; their registries are process-local.

The worker healthcheck verifies a recent heartbeat, database lock-connection
availability, and a running scheduler. It does not certify successful
completion of every monitoring job.

### Ownership and shutdown

A dedicated PostgreSQL advisory lock rejects a second worker using the same
database. The worker checks its lock connection every five seconds and exits
on a detected connection failure. This is a single-worker deployment, not
distributed scheduling or strict fencing during network partitions.

SIGTERM and SIGINT request shutdown. Running scheduler jobs are awaited
before releasing the lock. Compose allows 120 seconds before forced shutdown.

Restart the API independently:

    docker compose restart backend

Stop or start monitoring independently:

    docker compose stop worker
    docker compose up -d --wait worker

Stopping or removing the laboratory through its scripts includes the worker.
PostgreSQL volumes remain preserved unless explicitly removed.

### Validated laboratory behavior

- API restart leaves the worker running and new metrics continue to arrive.
- API caches reload from persisted device and metric data.
- Worker metrics respond over the internal Docker network.
- Worker shutdown returns exit code zero.
- API readiness remains available while the worker is stopped.
- Worker restart restores a healthy monitoring process.

## Monitoring task health

`GET /health/monitoring` reports the persisted state of ping, SNMP system
snapshots, and SNMP interface collection. It does not trigger collection.

Each task stores its current execution identifier, start and finish times,
duration, device counts, last fully successful execution, and consecutive
failed executions. The table retains one current state per task, not a
complete execution history.

Execution outcomes are:

- `SUCCESS`: all attempted devices completed successfully.
- `PARTIAL`: some devices succeeded and others failed.
- `FAILED`: all attempted devices failed, or the execution raised an exception.
- `EMPTY`: no devices were available.
- `RUNNING`: the execution started and has not recorded completion.

An offline ping result is a valid measurement. An SNMP device returning no
interface samples counts as a failed device collection.

Freshness uses PostgreSQL time and the start of the latest execution.
After three configured intervals, completed tasks become `stale` and
running tasks become `stuck`. Future timestamps produce `clock_error`.
Tasks without a recorded execution report `never_run`.

The endpoint returns HTTP 503 for degraded monitoring or unavailable
database state. Recent healthy, running, or idle monitoring returns HTTP
200. A running task has not yet established its current outcome.
Partial SNMP collection can therefore return HTTP 503 while the worker
continues collecting successfully from supported devices.

`/health/ready` checks API availability separately. Do not use
`/health/monitoring` as the API container readiness check.

Only the three collection tasks are covered; correlation jobs are excluded.
Consecutive failures count `FAILED` executions and reset after other
completed outcomes. `last_success_at` changes only after `SUCCESS`.

### Laboratory validation

Stop the worker and keep the API running. After the freshness thresholds
expire, all three tasks should report `stale`, while `/health/ready`
continues returning HTTP 200.

Start the worker again and allow at least one collection interval plus
execution time. Verify that every task has a new `started_at`, a completed
outcome, and recent data. Devices without SNMP support may remain
`PARTIAL` after recovery.

This stop and recovery scenario was validated locally, alongside a backend
suite of 624 passing tests with 86.56% coverage.

## Monitoring health dashboard

The overview at `/portfolio` displays API readiness separately from the
health of ping, SNMP system, and SNMP interface collection.

The monitoring panel shows each task's health, latest start time, and
device success and failure counts. HTTP 503 monitoring responses retain
their task details so partial collection and overdue tasks remain visible.

Checks run when the page opens and when Refresh monitoring is selected.
The panel displays the server check timestamp; it does not refresh
automatically or trigger collection. Requests time out after eight seconds.

If monitoring cannot be read, previous task rows are cleared and an
unavailable message is shown. API readiness is checked independently.

Browser tests intercept the APIs and cover healthy, partial, failed,
overdue, stuck, missing, clock-error, running, and idle states, along with
connection failure, retry, invalid task lists, and separate API readiness.

## Overview data availability

Overview cards use API results without sample fallback scores.
Failed requests, invalid JSON, and missing or invalid scores display
Unavailable. Valid scores must be finite numbers between 0 and 100;
zero is a valid result.

Each request is independent and has an eight-second timeout. A failed
card does not hide successful results from other endpoints.

Refresh overview retries the summary requests. After a failed request,
the affected card clears its previous score and progress indicator.
Notification history distinguishes an unavailable request from an empty
successful result.

The overview status reports Overview incomplete when any summary request
has no usable result. API readiness and monitoring task health remain
separate indicators.

## Measured score data quality

Health, gaming, streaming and video-call scores use stored ping metrics from
one device. These scores are project heuristics, not application performance
guarantees or a network-wide assessment.

### Device selection

All four endpoints accept an optional positive `device_id`.
Without it, the device with the latest metric is selected.
The dashboard requests health first and passes its device ID to the other
three score endpoints. Responses for a different device are discarded.
If health is unavailable, remaining responses are checked against the first
identified device. Selection is evaluated again on each overview refresh.

The SLA card retains its separate historical query and sampling policy.

### Availability policy

The query examines up to 100 latest records for the selected device.
The evaluation window is 300 seconds, with a minimum of three complete
ONLINE samples. Latency, jitter and packet loss must be finite and
non-negative; packet loss must not exceed 100 percent.

The latest sample must be complete and no older than three monitoring
intervals. Missing measurements are never replaced with zero.
Real zero measurements remain valid.

Unavailable responses retain HTTP 200 and return `available: false`,
null score and recommendation fields, and a data quality reason:

- `NO_DATA`: no samples for the selected device.
- `FUTURE_TIMESTAMP`: the latest sample is ahead of the database clock.
- `STALE`: the latest sample exceeds the freshness threshold.
- `INCOMPLETE`: the latest sample is not ONLINE or has missing/invalid inputs.
- `INSUFFICIENT_SAMPLES`: fewer than three complete samples in the window.

Responses include the device, evaluation time, latest sample time, sample
counts, missing/invalid measurement counts and calculation inputs.
Score responses use `Cache-Control: no-store`.

### Calculation and limitations

Calculations use the latest complete sample for latency, jitter and packet
loss. Latency spread and spike context use complete samples in the window.
Incomplete and offline samples do not enter that latency context; sample
counts do not establish uninterrupted monitoring coverage.

Health stability uses the versioned project heuristic
`clamped_100_minus_latency_spread_ms_v1`:
`round(max(0, min(100, 100 - latency_spread_ms)))`.
This mapping is not a calibrated or standardized quality model.

The window and minimum sample count are project policy choices.
Ping metrics do not measure throughput, application-server paths, codecs
or actual video playback. Resolution and application readiness labels are
heuristic estimates. A high score against the local simulator does not
demonstrate Internet streaming or gaming performance.

Refresh reads stored data and does not trigger a monitoring cycle.
Freshness shown in the dashboard is evaluated at request time.

## Per-device SNMP settings

Device creation, update and read responses expose snmp_enabled and snmp_port.
New devices default to SNMP disabled. Existing devices remain enabled after migration.
The port accepts integers from 1 to 65535; null uses the global SNMP_PORT.
Updating unrelated fields preserves SNMP settings. An explicit null port restores the global fallback.

Scheduled SNMP collectors skip disabled devices and count only enabled targets.
With no enabled targets, collection returns an empty result. Ping remains independent.
Manual system, snapshot creation and sysdescr routes return HTTP 409 when SNMP is disabled.
Historical snapshots and interface traffic remain readable, subject to their freshness information.
Existing authentication and role requirements remain in effect.
Per-device community strings and SNMPv3 credentials are outside this change.

### Laboratory configuration

Enable SNMP on the simulator with port 1161; disable SNMP on ping-only devices.
Configure these fields through the authenticated device update endpoint.
The startup script preserves inventory settings and does not overwrite device configuration.
Live validation confirmed three successful ping targets and one successful target for each SNMP task.

## Dashboard score device selection

The portfolio dashboard provides a Score device ID field.
Enter a positive integer and click Refresh overview to request
health, gaming, streaming and video-call scores for that device.

The entered ID remains selected for subsequent refreshes while
the page stays open. Clear the field to restore automatic device
selection on each refresh. The choice is not saved across reloads.

Responses identifying another device are discarded. A device
without usable measurements displays unavailable scores without
falling back to another device.

SLA retains its separate historical query and is not filtered
by this selector. Existing authentication rules are unchanged.
