# Operational Runbook - Endpoint Observability Platform

This runbook provides system administrators, SREs, and developers with guidelines for starting, stopping, monitoring, rollback, and troubleshooting the Endpoint Observability Platform.

---

## 1. System Architecture Quick Reference

The platform consists of the following services:
- **FastAPI API Service (`api.py`)**: Handles REST endpoints, authentication (JWT/OAuth), UI dashboard serving, and SLA report generation.
- **Probe Engine / Monitor Daemon (`app.py`)**: Periodically schedules and evaluates individual endpoints and sequence chains.
- **Redis Stream Broker**: Functions as the high-throughput buffer for ingestion telemetry.
- **TimescaleDB**: Stores time-series metric data and aggregates uptime, SLA performance, and p95 metrics.
- **SQLite Database (`app.db`)**: Stores persistent application configurations (companies, tokens, users, step chains) and audit logs.
- **Prometheus & Grafana**: Export and visualize real-time observability telemetry.

---

## 2. Start & Stop Operations

### Start Procedures
1. **Initialize SQLite Database schema & Seed Demo Data**:
   Ensure you have the required python dependencies installed, then run the DB initialization and seeding scripts:
   ```powershell
   python database.py
   python load_test_2.py
   ```
2. **Launch the Containerized Stack**:
   Verify Docker is running, then spin up the services in background mode:
   ```powershell
   docker compose up --build -d
   ```
3. **Verify Containers Status**:
   Ensure all containers are in the `running` state:
   ```powershell
   docker compose ps
   ```

### Stop Procedures
1. **Stop Services (Graceful)**:
   Bring down the container stack while keeping persistent database volumes intact:
   ```powershell
   docker compose down
   ```
2. **Stop and Purge Storage Volumes (Fresh Reset)**:
   To completely clear all time-series telemetry databases and Grafana settings alongside the containers:
   ```powershell
   docker compose down -v
   ```
3. **Restart a Single Service**:
   To restart only the FastAPI API backend or Probe Engine:
   ```powershell
   docker compose restart api
   docker compose restart monitor
   ```

---

## 3. Health Checks & Verification

### FastAPI Backend Health check
Validate the API backend server is running and database pool connections are active:
- **URL**: `http://localhost:8000/monitoring/status` (or `http://127.0.0.1:8000/`)
- **CLI Check**:
  ```powershell
  Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -UseBasicParsing
  ```
  *(Expected: Status code `200 OK` and index HTML content).*

### Prometheus Scrape Health
Validate that Prometheus can successfully scrape metric endpoints on port `8003`:
- **URL**: `http://localhost:8003/metrics`
- **CLI Check**:
  ```powershell
  Invoke-WebRequest -Uri "http://localhost:8003/metrics" -UseBasicParsing
  ```
  *(Expected: Prom HTTP status metrics output starting with `# HELP` and `# TYPE` annotations).*

---

## 4. Rollback Procedures

### Automated Canary/Blue-Green Rollback
If a new deployment is initiated, the rollout script automatically handles checks:
```powershell
./simulate_blue_green.ps1
```
- **Detection**: The script launches the new Green container and runs 5 health checks.
- **Auto-Rollback**: If any health check fails (e.g. database connection or dependency timeout), the script immediately terminates the Green container stack, keeping the production traffic safely routed to the existing Blue stack.

### Manual Service Rollback
If an unhealthy version was promoted, manually revert to the last stable state:
1. **Rollback codebase changes**:
   ```powershell
   git checkout tags/v1.0.0
   ```
2. **Re-deploy the stable image stack**:
   ```powershell
   docker compose down
   docker compose up --build -d
   ```

---

## 5. Monitoring & Metrics Observability

### PromQL Querying (Prometheus UI)
Open `http://localhost:9090` to execute direct PromQL telemetry checks:
- **Ingestion Lag check**:
  ```promql
  ingestion_lag_seconds
  ```
- **API Errors count**:
  ```promql
  ingestion_errors_total
  ```

### Grafana Visualisation Dashboards
Open `http://localhost:3000` (Default Credentials: `admin / admin`) to access the auto-provisioned dashboards:
- **Postgres Latency Analytics**: Displays average response latencies, success rates, and active alert state changes.

---

## 6. Troubleshooting Guide

### Issue: TimescaleDB Connection Failures
**Symptoms:** API logs show `Waiting for TimescaleDB... Attempt X/10` or connection timeouts.
**Remedies:**
1. Verify the TimescaleDB container is running:
   ```powershell
   docker compose ps timescale
   ```
2. Check PostgreSQL service logs:
   ```powershell
   docker compose logs timescale
   ```
3. Test direct psql connectivity:
   ```powershell
   docker compose exec timescale psql -U postgres -d postgres -c "SELECT 1;"
   ```

### Issue: Ingestion Lag (Redis Buffer Backlog)
**Symptoms:** Prometheus metric `ingestion_lag_seconds` spikes or Grafana charts show delayed metrics.
**Remedies:**
1. Check Redis memory usage:
   ```powershell
   docker compose exec redis redis-cli info memory
   ```
2. Verify the consumer worker loop in `api.py` is processing stream messages:
   ```powershell
   docker compose logs api
   ```
3. Inspect pending messages in the Redis stream:
   ```powershell
   docker compose exec redis redis-cli XPENDING probe_results worker_group
   ```

---

## 7. Disaster Recovery & Backup

### Backup SQLite Configs
To create a backup copy of the SQLite configuration database:
```powershell
Copy-Item .\app.db -Destination .\backups\app_backup_$(Get-Date -Format "yyyyMMdd").db
```

### Backup TimescaleDB Time-Series Data
Execute a pg_dump to backup target database metrics:
```powershell
docker compose exec timescale pg_dump -U postgres -d postgres > backup_timescale.sql
```
