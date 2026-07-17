from prometheus_client import Counter
from prometheus_client import Histogram
from prometheus_client import Gauge

REQUESTS = Counter(
    "requests_total",
    "Total requests made",
    [
    "company_name",
    "endpoint_name",
    "endpoint_url",
    "status",
    "reason"
]
)

PAYLOAD_SIZE = Histogram(
    "payload_size_bytes",
    "Payload size in bytes",
    ["company_name", "endpoint_name", "endpoint_url"]
)

LATENCY = Histogram(
    "request_latency_milliseconds",
    "Request latency in milliseconds",
    ["company_name", "endpoint_name", "endpoint_url"],
    buckets=[10,25,50,75,100,250,500,1000,2500,5000]
)

ERRORS = Counter(
    "request_errors_total",
    "Total request errors",
    ["company_name", "endpoint_name", "endpoint_url"]
)

LAST_PROBE_TIMESTAMP = Gauge(
    "last_probe_timestamp_seconds",
    "Last successful probe timestamp",
    ["company_name", "endpoint_name", "endpoint_url"]
)

QUEUE_SIZE = Gauge(
    "work_queue_size",
    "Current work queue size"
)
QUEUE_UTILIZATION = Gauge(
    "work_queue_utilization_percent",
    "Queue utilization percentage"
)


INGESTION_LAG = Histogram(
    "ingestion_lag_seconds",
    "Time from probe creation to database ingestion",
    buckets=[0.1, 0.5, 1, 2, 5, 10, 20, 30, 60]
)

INGESTION_ERRORS = Counter(
    "ingestion_errors_total",
    "Redis to DB ingestion failures"
)