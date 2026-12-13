# NetPulse Network Observability Platform

NetPulse is a network observability platform built with FastAPI, PostgreSQL, Prometheus metrics, SNMP monitoring and Docker.

It collects network signals, evaluates infrastructure health, detects anomalies, deduplicates alerts and correlates related events into operational incidents.

> **Project status:** Active development. NetPulse is suitable for local evaluation and portfolio demonstration, but it is not yet considered production-ready.

## Highlights

* JWT authentication and role-based access control
* Network device management
* ICMP and SNMP monitoring
* Prometheus metrics
* Alert detection and deduplication
* Incident management and timelines
* Explainable alert correlation
* Network quality and risk analytics
* WebSocket updates
* Operational dashboards
* PostgreSQL persistence and Alembic migrations
* Docker Compose development environment
* Automated tests and GitHub Actions
* CodeQL and dependency monitoring

## Why NetPulse?

Traditional monitoring tools often produce many isolated alerts for a single network failure. NetPulse attempts to turn those signals into useful operational context.

A typical event moves through the following lifecycle:

```text
Network signal
    |
    v
Metric or event
    |
    v
Alert detection
    |
    v
Deduplication
    |
    v
Correlation decision
    |
    v
New or existing incident
    |
    v
Operational dashboard and metrics
```

## Architecture

```mermaid
flowchart TD
    User["Operator"]
    API["FastAPI API and dashboards"]
    DB[("PostgreSQL")]
    Monitor["Monitoring and correlation workers"]
    Metrics["Prometheus metrics"]
    Devices["Network devices"]

    User --> API
    API --> DB
    Monitor --> DB
    Monitor --> Devices
    API --> Metrics
```

The FastAPI application currently serves both the API and the operational portfolio dashboards. A standalone React frontend is planned but is not currently included in the Docker Compose stack.

## Technology Stack

### Backend

* Python 3.12
* FastAPI
* SQLAlchemy
* Alembic
* Pydantic
* PostgreSQL
* Uvicorn

### Monitoring and observability

* PySNMP
* ICMP monitoring
* Prometheus client
* WebSockets
* Structured application logging

### DevOps and quality

* Docker
* Docker Compose
* GitHub Actions
* GitHub Container Registry
* Dependabot
* CodeQL
* Pytest

## Repository Structure

```text
backend/     FastAPI application, database models, services and tests
docs/        Architecture notes, screenshots and technical documentation
infra/       Infrastructure-related configuration
scripts/     Automation and portfolio utilities
.github/     CI workflows, templates and repository automation
```

## Quick Start

### Requirements

Install the following tools:

* Git
* Docker Desktop
* Docker Compose

### 1. Clone the repository

```bash
git clone https://github.com/edmundito012/netpulse-network-observability-platform.git
cd netpulse-network-observability-platform
```

### 2. Create the local environment file

Linux or macOS:

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Generate a secure local secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Open `.env` and replace the placeholder assigned to `SECRET_KEY` with the generated value.

Never commit the `.env` file.

### 3. Start the platform

```bash
docker compose up --build
```

Docker Compose waits for PostgreSQL to become healthy, applies the Alembic migrations and then starts the API.

### 4. Open NetPulse

| Resource              | URL                                          |
| --------------------- | -------------------------------------------- |
| API root              | http://localhost:8000                        |
| Health check          | http://localhost:8000/health                 |
| Swagger UI            | http://localhost:8000/docs                   |
| ReDoc                 | http://localhost:8000/redoc                  |
| Prometheus metrics    | http://localhost:8000/metrics                |
| Portfolio dashboard   | http://localhost:8000/portfolio              |
| Correlation dashboard | http://localhost:8000/portfolio/correlations |

Some portfolio routes may depend on seeded or previously collected data.

### 5. Stop the platform

```bash
docker compose down
```

To remove the local PostgreSQL volume as well:

```bash
docker compose down --volumes
```

> Removing the volume permanently deletes the local NetPulse database.

## Real-Device Laboratory

NetPulse includes a reproducible PowerShell workflow for running a local
observability laboratory with real devices connected to the same network.

The laboratory uses Docker Compose, PostgreSQL, and the NetPulse backend.
Its database volume is preserved between sessions.

### Requirements

- Windows PowerShell 5.1 or PowerShell 7
- Docker Desktop with Docker Compose
- A configured `.env` file
- Devices connected to the same local network
- Stable IP addresses or DHCP reservations

### Start the laboratory

```powershell
.\scripts\lab-start.ps1

Start without rebuilding the backend image:
.\scripts\lab-start.ps1 -NoBuild

Available endpoints:
- API documentation: http://localhost:8000/docs
- Portfolio dashboard: http://localhost:8000/portfolio
- Readiness endpoint: http://localhost:8000/health/ready
Inspect laboratory status
.\scripts\lab-status.ps1

Display more recent metrics per device:
.\scripts\lab-status.ps1 -MetricLimit 10

The command reports service health, backend readiness, registered devices,
recent measurements, and active alerts.
Stop the laboratory
.\scripts\lab-stop.ps1

Remove the containers and network while preserving the database volume:
.\scripts\lab-stop.ps1 -RemoveContainers

Use DHCP reservations so monitored devices retain the same IP address.
Never publish credentials, MAC addresses, router administration access,
PostgreSQL, or the development API.
See [lab-guide.md](docs/lab-guide.md) for the complete procedure.
### SNMP simulation

Interface traffic rates are calculated in bps and Mbps from consecutive samples with continuity metadata.

The laboratory includes a Net-SNMP agent in the Docker Compose `lab`
profile. The start script launches it alongside PostgreSQL and the backend.

Register its private Docker address `172.30.250.10` through the device API
to collect system snapshots and SNMP collection events automatically.

The status script reports system snapshots and interface samples, including operational status and 64-bit traffic counters. The simulator's
published UDP port is restricted to `127.0.0.1:1161`.

See [the SNMP laboratory guide](docs/lab-guide.md#snmp-simulation-laboratory)
for registration, OIDs, network configuration, and validation.

### API and monitoring processes

Docker Compose runs the API and monitoring worker as separate services.
The worker owns periodic ping, SNMP collection, and optional correlation.
The API refreshes its caches from PostgreSQL and sends WebSocket updates.

API readiness checks database access independently of worker availability.
Worker metrics are available inside Docker at `http://worker:9101/metrics`.
A PostgreSQL advisory lock limits monitoring to one worker per database.

See [worker operation and limitations](docs/lab-guide.md#separate-api-and-monitoring-worker).

## Local Backend Development

Create and activate a Python virtual environment.

Windows PowerShell:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
uv sync --locked --all-groups
```

Linux or macOS:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
uv sync --locked --all-groups
```

Set the required environment variables, apply migrations and start the application:

```bash
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

The backend will be available at:

```text
http://localhost:8000
```

## Testing

Run the complete backend test suite inside Docker:

```bash
docker compose exec backend python -m pytest
```

Run a specific test:

```bash
docker compose exec backend python -m pytest tests/path_to_test.py -v
```

The repository currently reports:

```text
354 passed
```

This value is generated from the automated project evidence and may change as the project evolves.

## Health and Metrics

### Health endpoint

```http
GET /health
```

The health response includes information about:

* application status;
* PostgreSQL connectivity;
* scheduler status;
* dashboard cache state;
* device-state cache.

### Prometheus endpoint

```http
GET /metrics
```

The endpoint exposes application and correlation-engine metrics in Prometheus format.

## Correlation Intelligence

The NetPulse Correlation Engine groups related network alerts into operational incidents using deterministic and explainable scoring.

Each decision can result in:

* matching an existing active incident;
* creating a new incident;
* taking no operational action.

The engine includes:

* signal classification;
* temporal correlation;
* device and severity matching;
* deterministic correlation keys;
* persisted decision history;
* idempotent application;
* PostgreSQL advisory locking;
* bounded background processing;
* Prometheus worker metrics;
* correlation analytics.

### Correlation API

```text
GET  /incident-correlations
GET  /incident-correlations/{correlation_id}
POST /incident-correlations/evaluate/{alert_id}
POST /incident-correlations/apply/{alert_id}
GET  /analytics/correlations
```

### Correlation dashboard

```text
http://localhost:8000/portfolio/correlations
```

Technical documentation:

[Correlation Engine Documentation](docs/correlation-engine.md)

![Correlation Intelligence Dashboard](docs/screenshots/correlation-intelligence-dashboard.png)

## Screenshots

### Incident Operations

![Incident Operations Dashboard](docs/screenshots/incident-operations-dashboard.png)

### Portfolio Dashboard

![Portfolio Dashboard](docs/screenshots/portfolio-dashboard.png)

### API Documentation

![Swagger API](docs/screenshots/swagger-api.png)

## Automated Project Evidence

<!-- NETPULSE:AUTO:START -->

Generated automatically from tests, commits, and screenshots.

_Last automation run: 2026-12-13 18:09 UTC_

### ✅ Automated Quality

- **Tests:** 714 passed
- **Warnings:** 2
- **CI:** GitHub Actions
- **Security:** CodeQL
- **Workflow:** Feature branch → Pull Request → CI → Merge

### 🧠 Recent Engineering Milestones

- ✨ **scores** — calculate measured scores with data quality
- 🐛 **dashboard** — replace fallback scores with unavailable states (#91)
- ✨ **dashboard** — display monitoring task health (#90)
- ✨ **monitoring** — persist collection task health (#89)
- ✨ **worker** — separate monitoring from API lifecycle (#88)
- 🧪 **dashboard** — automate interface traffic browser checks (#87)
- ✨ **dashboard** — display SNMP interface traffic (#86)
- ✨ **api** — expose interface traffic freshness (#85)
- ✨ **snmp** — calculate interface traffic ratesfeat(snmp): calculate interface traffic rates (#84)
- ✨ **snmp** — collect and persist interface counters (#83)

### 📸 Automated Screenshots

#### Correlation Intelligence Dashboard

![Correlation Intelligence Dashboard](docs/screenshots/correlation-intelligence-dashboard.png)

#### Incident Operations Dashboard

![Incident Operations Dashboard](docs/screenshots/incident-operations-dashboard.png)

#### Portfolio Dashboard

![Portfolio Dashboard](docs/screenshots/portfolio-dashboard.png)

#### Redoc Api

![Redoc Api](docs/screenshots/redoc-api.png)

#### Redoc

![Redoc](docs/screenshots/redoc.png)

#### Swagger Api

![Swagger Api](docs/screenshots/swagger-api.png)

#### Swagger

![Swagger](docs/screenshots/swagger.png)

<!-- NETPULSE:AUTO:END -->

## Security

NetPulse is currently under active development. Security fixes are applied to the `main` branch.

Do not report vulnerabilities through public GitHub issues. Follow the instructions in [SECURITY.md](SECURITY.md) and contact the maintainer privately.

Never commit:

* `.env` files;
* database passwords;
* JWT secret keys;
* Telegram credentials;
* production connection strings.

## Current Limitations

NetPulse is not yet presented as a production-ready or horizontally scalable monitoring platform.

Current limitations include:

* no standalone frontend deployment;
* no published performance baseline;
* no Kubernetes deployment;
* no long-term time-series storage strategy;
* limited real-device integration evidence;
* monitoring uses a single worker without distributed scheduling;
* production availability and recovery objectives are not yet defined.

These limitations are being addressed incrementally through documented and tested changes.

## Roadmap

Near-term priorities:

* complete reproducible Docker environment;
* improve worker failure detection and monitoring freshness;
* version the public API;
* improve integration and migration testing;
* add a reproducible SNMP simulation laboratory;
* publish performance baselines;
* add OpenTelemetry traces;
* build a standalone React and TypeScript interface;
* add Grafana integration;
* provide Kubernetes and Helm deployment examples.

## Contributing

1. Fork the repository.
2. Create a feature branch.
3. Make a focused change.
4. Add or update tests.
5. Confirm that migrations and Docker Compose still work.
6. Open a pull request with testing and operational-impact details.

Example branch:

```bash
git checkout -b feat/example-feature
```

Use focused conventional commit messages:

```text
feat(correlation): add correlation rule
fix(alerts): prevent duplicate alert creation
test(incidents): cover concurrent incident updates
docs(architecture): document worker lifecycle
```

## License

NetPulse is licensed under the [MIT License](LICENSE).
