# System Architecture Diagram - Endpoint Observability Platform

This document describes the high-level architecture and design of the platform.

## 1. System Components Diagram (Mermaid)

The following Mermaid diagram is editable. It displays how data flows from the Web UI through the API gateway, worker daemon, message broker, and databases:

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

## 2. Ingestion & telemetry pipeline flow
1. **Target Evaluation**: The `Probe Engine (Monitor Daemon)` evaluates target HTTP latency of external APIs, step outputs, and authentication refreshes.
2. **Buffer Stream**: Telemetry metrics are published to the `Redis Stream` queue (via XADD).
3. **Continuous Ingestion**: The background `Consumer Worker` (running inside FastAPI) consumes messages from Redis and performs bulk inserts into `TimescaleDB`.
4. **Real-time Aggregation**: TimescaleDB continuous aggregates compute hourly latency metrics, SLA uptime, and p95 benchmarks in real time.
5. **Dashboard Visualization**: Grafana queries TimescaleDB via SQL and Prometheus via PromQL to plot latency curves, status changes, and alerting rules.
