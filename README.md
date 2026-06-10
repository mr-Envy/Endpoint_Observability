# Phase 2 – Dynamic Catalogue & Hot Reload

## Overview

Phase 2 replaces the static endpoint catalogue with a persistent SQLite-backed configuration system. Endpoints and companies can now be managed dynamically through a FastAPI-based Configuration API without restarting the monitoring service.

---

## Persistent Catalogue

Endpoint configuration is now stored in SQLite.

### Companies Table

Stores company information.

### Endpoints Table

Stores monitored endpoint configuration including:

* Company association
* Endpoint name
* Endpoint URL
* Probe frequency

Configuration persists across application restarts.

---

## Configuration API

A FastAPI service provides CRUD operations for managing companies and endpoints.

### Company Endpoints

```http
GET    /companies
POST   /companies
PUT    /companies/{company_id}
DELETE /companies/{company_id}
```

### Endpoint Endpoints

```http
GET    /endpoints
POST   /endpoints
PUT    /endpoints/{endpoint_id}
DELETE /endpoints/{endpoint_id}
```

Changes can be applied without redeploying or restarting the probe engine.

---

## Input Validation

The API validates:

* HTTP/HTTPS URL format
* Duplicate endpoint URLs
* Probe frequency range (1–3600 seconds)
* Valid company references through foreign key constraints

Invalid configurations are rejected before being stored.

---

## Audit Logging

All configuration changes are recorded in the audit log.

Each entry contains:

* Actor
* Action
* Timestamp
* Details

Tracked actions:

* CREATE_COMPANY
* UPDATE_COMPANY
* DELETE_COMPANY
* CREATE_ENDPOINT
* UPDATE_ENDPOINT
* DELETE_ENDPOINT

Audit logs are accessible through:

```http
GET /audit-logs
```

---

## Hot Reload

The monitoring engine automatically reloads endpoint configuration from SQLite every 30 seconds.

Benefits:

* No service restart required
* New endpoints become active automatically
* Deleted endpoints stop being probed automatically
* Updated endpoint configurations are applied automatically

Reload latency:

```text
30 seconds
```

This satisfies the requirement of configuration propagation within 60 seconds.

---

## Acceptance Validation

### Endpoint Addition

✓ Endpoints added through the API appear in the monitoring engine without restart.

✓ New metrics become available in Prometheus and Grafana within the required time window.

### Endpoint Removal

✓ Deleted endpoints stop being probed automatically.

✓ Removal propagates within the required time window.

### Configuration Management

✓ CRUD operations supported for companies.

✓ CRUD operations supported for endpoints.

✓ Persistent storage implemented.

✓ Audit logging implemented.

✓ Input validation implemented.
