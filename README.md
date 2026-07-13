# Endpoint Observability Platform (Phase 4 – Advanced Functionality & Self-Serve UI)

## Overview

Phase 4 enhances the Endpoint Observability platform into an enterprise-grade, secure, multi-tenant application with an interactive control plane. It adds sequenced multi-step call chains, robust JWT authentication, role-based access control (RBAC), automated SLA reporting, a background alerting engine, and a premium dark-themed web dashboard.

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

---

## Architecture Design

```mermaid
graph TD
    subgraph Web UI
        F[frontend/index.html] -->|API Calls / Cookies| API[api / FastAPI]
    end
    subgraph Edge / Workers
        M[endpoint-monitor] -->|HTTP Probes / Chains| T[Mock Targets]
        M -->|Pipeline Batching| R[(Redis Stream)]
    end
    subgraph Storage & Analytics
        API -->|Scoping & Auth| sqlite[(SQLite: app.db)]
        API -->|Alert Scans / SLA| TS[(TimescaleDB)]
        C[Ingestion Consumer] -->|XREAD| R
        C -->|Buffered INSERT| TS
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

## Verification & Manual Testing

### API Syntax Checks
Verify code correctness:
```powershell
python -m py_compile database.py
python -m py_compile timescale_database.py
python -m py_compile app.py
python -m py_compile api.py
```
*(Acceptance Criteria: 0 syntax errors, successful compilation)*
