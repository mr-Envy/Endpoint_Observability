# Phase Development Documentation - Phases 1 to 5

This document details the goals, design decisions, and verification steps of all five core development phases of the Endpoint Observability Platform.

---

## Phase 1: Database Schema & Ingestion Core
### Goals
- Establish the SQLite storage engine for companies, endpoints, auth tokens, sequence chains, steps, and audit logs.
- Build the local SQLite monitor runner evaluating target HTTP latency, status codes, and HTTP methods.

### Technical Achievements
- Structured `database.py` with schema schemas and helper functions.
- Enforced cryptographic password hashing and data isolation bounds.

---

## Phase 2: Aggregated Views & Prometheus Telemetry
### Goals
- Integrate TimescaleDB for high-throughput time-series metrics.
- Expose key application statistics to Prometheus.

### Technical Achievements
- Configured continuous aggregate views in PostgreSQL for hourly performance data.
- Initialized Prometheus metric collectors (`INGESTION_LAG`, `INGESTION_ERRORS`) in `metrics.py`.

---

## Phase 3: Redis Pipeline & Worker Ingestion
### Goals
- Decouple target monitoring evaluation from direct database writes.
- Scale ingestion throughput using a Redis Stream message broker.

### Technical Achievements
- Integrated Redis Stream buffering in `app.py` and a background consuming worker thread inside `api.py`.
- Auto-provisioned Grafana datasources and continuous dashboards on container startup.

---

## Phase 4: Step Chaining & Scoped Web Control Plane
### Goals
- Create multi-step sequence chains running sequenced HTTP probes (e.g. auth login -> retrieve token -> GET resource).
- Build a responsive dark-themed Single Page App.

### Technical Achievements
- Implemented step JSONPath value extraction and variable substitution.
- Configured company scoping rules and RBAC limits for admin vs read-only users.

---

## Phase 5: Automated Verification & Rollout Pipeline
### Goals
- Achieve $\ge 80\%$ test coverage on core files.
- Enable static analysis and reproducible IaC manifest builds.

### Technical Achievements
- Developed automated Pytest suite checking auth cryptography, database logic, and API endpoints.
- Wrote unified check runner `run_local_checks.ps1` and GitHub Actions pipeline `ci.yml`.
- Developed `simulate_blue_green.ps1` for Blue-Green container deployment testing and rollbacks.
