# Endpoint Observability Platform - Phase 1

## Project Overview

This project implements an endpoint observability platform that continuously monitors a predefined set of HTTP endpoints and exports operational metrics to Prometheus for visualization in Grafana.

The system performs asynchronous health checks every second and captures latency, availability, payload size, and request statistics for each monitored endpoint.

---

## Objectives

Phase 1 focuses on:

* Endpoint monitoring
* Metrics collection
* Prometheus integration
* Grafana dashboards
* Dockerized deployment

---

## Architecture

```text
Endpoints
    │
    ▼
Endpoint Monitor (Python + AsyncIO)
    │
    ▼
Prometheus
    │
    ▼
Grafana
```

---

## Technology Stack

* Python 3.x
* aiohttp
* asyncio
* Prometheus Client
* Prometheus
* Grafana
* Docker
* Docker Compose

---

## Monitored Endpoints

Each endpoint contains:

* company_id
* endpoint_name
* endpoint_url

Configured statically inside the application.

---

## Captured Metrics

For every probe execution:

* Timestamp
* HTTP Status Code
* Reason Phrase
* Response Latency (ms)
* Payload Size (bytes)
* Endpoint URL
* Company ID

Metrics are exported through the Prometheus exporter endpoint.

---

## Dashboards

### 1. P50 Latency Per Endpoint

Displays median latency for each monitored endpoint.

### 2. P95 Latency Per Endpoint

Displays high-percentile latency for identifying performance spikes.

### 3. Requests Per Second Heatmap

Visualizes request throughput over time.

### 4. Payload Size Distribution

Histogram showing payload size distribution across endpoints.

### 5. Error Rate Per Company

Displays request failures grouped by company.

### 6. Top N Slow Endpoints

Table listing endpoints with highest observed latency.

---

## Docker Deployment

Build and start all services:

```bash
docker compose up --build
```

Stop services:

```bash
docker compose down
```

---

## Service Ports

| Service          | Port |
| ---------------- | ---- |
| Endpoint Monitor | 8000 |
| Prometheus       | 9090 |
| Grafana          | 3001 |

---

## Access URLs

Metrics Endpoint:

http://localhost:8000/metrics

Prometheus:

http://localhost:9090

Grafana:

http://localhost:3001

---

## Grafana Dashboard Export

Dashboard JSON is stored under:

grafana/dashboards/

---

## Graceful Shutdown

The monitoring service handles termination signals and:

* Stops accepting new probe cycles
* Completes in-flight requests
* Preserves exported metrics
* Exits cleanly

---

## Deliverables Completed in Phase 1

* Endpoint Monitor Service
* Prometheus Integration
* Grafana Dashboards
* Dockerfile
* Docker Compose Deployment
* Dashboard JSON Export

---

## Performance Validation

* Test Configuration:
- 100 monitored endpoints
- Probe interval: 1 second

* Resource Usage:
- CPU Usage: 9.5%
- Memory Usage: 54 MB

* Result:
✓ Supports 100 endpoints
✓ CPU below 30%
✓ Memory below 250 MB
✓ Async scheduler handled all probes successfully
✓ Prometheus metrics exported correctly
✓ Grafana dashboards populated successfully
✓ Graceful shutdown implemented

---
### Resource Usage Validation

| Metric | Requirement | Observed |
|----------|----------|----------|
| CPU Usage | <= 30% | 9.5% |
| Memory Usage | <= 250 MB | 54 MB |
| Endpoints | >= 100 | 100 |

---