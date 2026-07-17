# Endpoint Observability Platform (Phase 5 – Productionisation, IaC & CI/CD)

## Overview

Phase 5 introduces production-grade quality controls, static analysis, automated integration testing, infrastructure-as-code (IaC), deployment pipelines, and canary/blue-green rollout scripts to the Endpoint Observability Platform.

---

## Key Features

### 1. Sequenced Multi-Step Probes
- **Sequence Chains**: Define dependencies between endpoints (e.g., execute authentication step first, then call data endpoints).
- **JSONPath Variable Extraction**: Extract runtime values (e.g. tokens, transaction IDs) from step responses using standard JSONPath notation (e.g., `$.access_token`).
- **Dynamic Replacements**: Inject extracted values into headers, URLs, or request bodies of subsequent steps using `{{variable_name}}` placeholders.
- **Cascade Aborts**: Automatically halts execution of the remaining steps in the sequence if any preceding step fails.
- **Independent Filtering**: Sequenced endpoints are filtered out from the main monitor schedule to prevent duplicate probing.
- **Sequence Steps CRUD**: Fully manage (create, edit, delete, and reorder) individual steps belonging to sequence chains globally or directly per chain.

### 2. User Authentication & Scoped RBAC
- **Secure Hashing**: Password storage secured with custom `pbkdf2_hmac` hashing (100,000 iterations + 16-byte random salts).
- **Default Seeding**: Default demo users automatically created at startup:
  - **Admin**: `admin / admin123` (global write privileges)
  - **Scoped User**: `user1 / user123` (read-only privileges, hard-scoped to Company ID 1)
- **FastAPI JWT**: Secure session verification supporting `Authorization: Bearer <token>` headers and HTTP-only cookie storage.
- **Scoped RBAC**:
  - **Tenant Scoping**: Scoped company users can only read/modify resources belonging to their designated company.
  - **Role Scoping**: Read-only users are strictly blocked from performing write actions (POST, PUT, DELETE).

### 3. Alerting & Notification Engine
- **Telemetry Scanners**: A background evaluator task analyzes TimescaleDB records.
- **Alert Conditions**: Automatically triggers alerts when `p95` latency exceeds 1 second for a 5-minute window.
- **Dispatchers**: Dispatches alert events to local audit logs and outputs notifications to mock Slack/email stdout logs.

### 4. Automated SLA Reports
- **On-Demand PDF generation**: Generate styled, formatted SLA tables showing uptime percent, average latency, and max latency using `ReportLab` directly at `/sla-report/download`.
- **Tenant Scope Enforcement**: Generated reports are hard-scoped to match the user's tenant permissions.

### 5. Self-Serve Dark-Mode UI
- **Single Page App**: A premium dark-themed SPA located in the `frontend/` directory, utilizing glassmorphism, modern Inter typography, and responsive layouts.
- **Dynamic CRUD Forms**: View, edit, add, or delete endpoints, auth tokens, companies, sequence chains, and audit logs.
- **Interactive Triggers**: Real-time telemetry table, login/logout session states, active alert banners, and SLA report download buttons.

### 6. Productionisation & Automated Pipelines (Phase 5)
- **Unit & Integration Testing**: Comprehensive test suite using `pytest` covering auth, DB, and APIs, achieving $\ge 80\%$ test coverage on core modules (`database.py`, `api.py`).
- **Static Analysis Quality Gates**: Automated checking for formatting lint compliance (`flake8`), security warnings (`bandit`), and dependency safety (`safety`).
- **Infrastructure as Code (IaC)**: Reproducible provisioning configs using Terraform to deploy the entire Redis, TimescaleDB, Grafana, and Prometheus monitoring stack.
- **Blue-Green Deployments**: PowerShell simulation script validating rolling container updates and automatic rollbacks on failed health checks.
- **CI Workflows**: GitHub Actions CI configuration to run lint and test verification checks on repository push/pull events.

---

## Architecture Design

```mermaid
graph TD
    subgraph Client Layer
        UI[Web UI / SPA] -->|HTTP/REST + JWT| API[FastAPI API Service]
        GR[Grafana Dashboard]
    end

    subgraph Config & Storage Layer
        API <-->|CRUD Config / Auth / RBAC| SQLITE[(SQLite: app.db)]
        PE[Probe Engine] -->|Read Targets| SQLITE
    end

    subgraph Telemetry Queue & Ingestion Pipeline
        PE -->|Publish Probe Results| REDIS[(Redis Stream)]
        REDIS -->|Consume Stream| CW[Consumer Worker - FastAPI]
        CW -->|Bulk Insert| TS[(TimescaleDB PostgreSQL)]
    end

    subgraph External Observation Targets
        PE -->|HTTP Requests| EXT[External APIs: GitHub, HTTPBin, Customer APIs]
    end

    subgraph Query & Analytics Layer
        TS -.->|SLA Queries / Alert Scans| API
        TS -->|SQL Queries| GR
    end

    subgraph Metrics & Observability
        API -->|Metrics Endpoint| PROM[Prometheus Scraper]
        PE -->|Metrics Endpoint| PROM
        PROM -->|PromQL| GR
    end
```

---

## Getting Started

### 1. Pre-requisites & Local Init
Ensure SQLite is initialized and data populated:
```powershell
python database.py
python load_test_2.py
```

### 2. Run the Stack
Start all services (TimescaleDB, Redis, API, Monitor Engine, Targets):
```powershell
docker compose up --build -d
```

### 3. Access the Dashboard
Open your browser and navigate to:
```text
http://localhost:8001
```

Log in using the default demo credentials:
* **Global Admin**: Username `admin`, Password `admin123`
* **Scoped User**: Username `user1`, Password `user123`

---

## Verification & Automated Testing

### 1. Automated Verification Checks
To execute the comprehensive test suite (with coverage) and static analysis lints locally:
```powershell
./run_local_checks.ps1
```
This utility automatically runs:
- **Lint Check**: `flake8 .` (formatting validation)
- **Security Check**: `bandit -x ./tests -ll -r .` (vulnerability search)
- **Dependency Audit**: `safety check --file requirements.txt` (outdated package check)
- **Test Suite**: `python -m pytest --cov=. --cov-report=term-missing` (verifying auth, DB, and API routes)

### 2. Blue-Green Deployment Simulation
To simulate a zero-downtime rolling rollout and automatic health check rollback:
```powershell
./simulate_blue_green.ps1
```

### 3. Infrastructure provisioning (IaC)
To initialize and provision the local stack via Terraform:
```powershell
cd terraform
terraform init
terraform apply -auto-approve
```

