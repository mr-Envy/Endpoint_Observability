# Phase 3 – Scalability & Edge Deployment

## Overview

Phase 3 transitions the Endpoint Observability platform into a highly scalable, distributed-ready architecture. It introduces a high-throughput, low-latency telemetry ingestion pipeline using **Redis Streams** as a buffer, and **TimescaleDB** for long-term time-series storage and analytical queries.

---

## Architecture & Scalability Design

The ingestion pipeline is decoupled to support $\ge$ 10,000 requests per second (RPS):

```mermaid
graph LR
    subgraph Edge / Workers
        M[endpoint-monitor] -->|HTTP Probes| T[Mock Targets]
    end
    subgraph Ingestion Pipeline
        M -->|Pipeline XADD| R[(Redis Stream: probe_results)]
        A[api / consumer] -->|XREAD| R
        A -->|Buffered bulk INSERT| TS[(TimescaleDB)]
    end
```

### 1. Stateless Edge Workers
The `endpoint-monitor` service is completely stateless, making it ready to be packaged and deployed as distributed edge containers or serverless functions (e.g., Cloudflare Workers). It reloads configuration dynamically from SQLite and pushes telemetry results to a centralized queue.

### 2. High-Performance Client Pooling
- **Connection Reuse**: The client utilizes `aiohttp.TCPConnector` with a bounded connection pool (`limit=2000`, `limit_per_host=500`) to maximize keep-alive connections and eliminate TCP handshake overhead.
- **Retries**: Workers retry transient network errors up to 3 times with a backoff delay (`RETRY_DELAY_SECONDS=0.1`).

### 3. Redis Pipelining & DB Batching
- Probe results are buffered in-memory and pushed to the Redis `probe_results` stream in batches of up to 1,000 using a Redis pipeline.
- The `api` ingestion consumer reads from the stream and performs buffered bulk inserts (`psycopg2.extras.execute_values`) into TimescaleDB, lowering database connection overhead.

---

## Long-Term Storage (TimescaleDB)

Analytical telemetry is stored in TimescaleDB with partitioned hypertables and continuous aggregates.

### Hypertables
The `probe_results` table is partitioned as a TimescaleDB hypertable over the `created_at` timestamp:
- `idx_probe_created_at` (created_at DESC)
- `idx_probe_company_endpoint` (company_name, endpoint_name)

### Continuous Aggregates & Materialized Views
- **`minute_metrics`**: A continuous aggregate calculating average latency, max latency, and request counts over a 1-minute time bucket (`time_bucket('1 minute', created_at)`).
- **`hourly_latency`**: A materialized view calculating p95 latency per hour bucket using `percentile_cont(0.95)`.
- **`company_error_counts`**: A materialized view tracking 4xx and 5xx error counts grouped by company.
- **Prepared Queries**: Custom views for `top_slow_endpoints`, `company_request_counts`, and `endpoint_availability`.

---

## Back-Pressure & Circuit Breakers

To avoid overwhelming degraded endpoints and protect the platform's resources:
- **Circuit Breaker**: When an endpoint fails 5 consecutive times, it triggers a circuit breaker that suspends probes to that URL for a 60-second cooldown period (`COOLDOWN_SECONDS=60`).
- **Queue Limits**: The scheduler uses a bounded queue (`maxsize=100000`). If workers fall behind and the queue exceeds capacity, new scheduling requests are dropped (`QueueFull` exception) to apply natural backpressure.

---

## Local Verification & Load Testing

### 1. Initialize Database & Populate 10,000 Endpoints
Ensure SQLite is initialized and 10,000 mock endpoints are loaded:
```powershell
python database.py
python load_test.py
```
*(Uses SQLite bulk transaction writes to populate all 10,000 endpoints in under 0.1 seconds).*

### 2. Run the Stack
Start all services in the background:
```powershell
docker compose up -d
```

### 3. Verify Telemetry & Ingestion
To verify active ingestion rates and check TimescaleDB counts:
```powershell
docker exec -it timescaledb psql -U postgres -d observability -c "SELECT COUNT(*) FROM probe_results;"
```

To run a verification check on request counts and error rates:
```powershell
docker exec -i endpoint-monitor python -c "
import urllib.request
metrics = urllib.request.urlopen('http://localhost:8000').read().decode().splitlines()
requests = 0
errors = 0
for line in metrics:
    if line.startswith('requests_total{'):
        requests += float(line.split()[-1])
    elif line.startswith('request_errors_total{'):
        errors += float(line.split()[-1])
print(f'Total Requests: {requests}')
print(f'Total Errors: {errors}')
print(f'Error Rate: {errors / requests * 100:.2f}%' if requests > 0 else 'Error Rate: N/A')
"
```
*(Acceptance Criteria: Error rate < 2% and database queries return in < 2 seconds).*
