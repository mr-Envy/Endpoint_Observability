import time
import asyncio
import aiohttp
import signal

from prometheus_client import start_http_server
from prometheus_client import Counter
from prometheus_client import Histogram
from prometheus_client import Gauge

REQUESTS = Counter(
    "requests_total",
    "Total requests made",
    [
    "company_id",
    "endpoint_name",
    "endpoint_url",
    "status",
    "reason"
]
)

PAYLOAD_SIZE = Histogram(
    "payload_size_bytes",
    "Payload size in bytes",
    ["company_id", "endpoint_name", "endpoint_url"]
)

LATENCY = Histogram(
    "request_latency_milliseconds",
    "Request latency in milliseconds",
    ["company_id", "endpoint_name", "endpoint_url"],
    buckets=[10,25,50,75,100,250,500,1000,2500,5000]
)

ERRORS = Counter(
    "request_errors_total",
    "Total request errors",
    ["company_id", "endpoint_name", "endpoint_url"]
)

LAST_PROBE_TIMESTAMP = Gauge(
    "last_probe_timestamp_seconds",
    "Last successful probe timestamp",
    ["company_id", "endpoint_name", "endpoint_url"]
)

def genEndpoints():
    endpoints = []

    for i in range(1, 35):
        endpoints.append({
            "company_id": "httpbin",
            "endpoint_name": f"httpbin_get_{i}",
            "endpoint_url": "http://httpbin.org/get"
        })

    for i in range(1, 34):
        endpoints.append({
            "company_id": "github",
            "endpoint_name": f"github_api_{i}",
            "endpoint_url": "https://api.github.com"
        })

    for i in range(1, 34):
        endpoints.append({
            "company_id": "jsonplaceholder",
            "endpoint_name": f"posts_api_{i}",
            "endpoint_url": "https://jsonplaceholder.typicode.com/posts"
        })
    
    return endpoints

# endpoints = genEndpoints()
# Uncomment for testing 

endpoints = [

    {
        "company_id": "httpbin",
        "endpoint_name": "httpbin_get",
        "endpoint_url": "http://httpbin.org/get"
    },

    {
        "company_id": "github",
        "endpoint_name": "github_api",
        "endpoint_url": "https://api.github.com"
    },

    {
        "company_id": "jsonplaceholder",
        "endpoint_name": "posts_api",
        "endpoint_url": "https://jsonplaceholder.typicode.com/posts"
    }

]


shutdown_event=asyncio.Event()

def shutdown():

    print("Shutdown signal received...")

    shutdown_event.set()

async def probe(session,endpoint):
    company_id = endpoint["company_id"]
    endpoint_name = endpoint["endpoint_name"]
    endpoint_url = endpoint["endpoint_url"]
    try:
        start=time.perf_counter()
        async with session.get(endpoint_url) as response:

            REQUESTS.labels(
                company_id=company_id,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url,
                status=str(response.status),
                reason=response.reason
            ).inc()

            content = await response.read()
            payload_size = len(content)

            PAYLOAD_SIZE.labels(
                company_id=company_id,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url
            ).observe(payload_size)

            print(f"Company: {company_id}")
            print(f"Endpoint: {endpoint_name}")
            print(f"URL: {endpoint_url}")
            print(f"Status: {response.status}" )
            
            end=time.perf_counter()
            latency_ms = (end - start) * 1000
            print(f"Latency: {latency_ms}" )

            LATENCY.labels(
                company_id=company_id,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url
            ).observe(latency_ms)

            LAST_PROBE_TIMESTAMP.labels(
                company_id=company_id,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url
            ).set(time.time())

    except Exception as e:
        ERRORS.labels(
            company_id=company_id,
            endpoint_name=endpoint_name,
            endpoint_url=endpoint_url
        ).inc()
        print(f"Company: {company_id}")
        print(f"Endpoint: {endpoint_name}")
        print(f"URL: {endpoint_url}")
        print(f"ERROR: {e}")

    print("-------------")



async def main():
    print("Starting...")
    start_http_server(8000)
    timeout = aiohttp.ClientTimeout(total=5)

    

    async with aiohttp.ClientSession(timeout=timeout) as session:
        while not shutdown_event.is_set():

            tasks = []
            for endpoint in endpoints:
                tasks.append(probe(session,endpoint))
                
            cycle_start = time.perf_counter()
            await asyncio.gather(*tasks, return_exceptions=True)
            cycle_duration = time.perf_counter() - cycle_start
            sleep_time = max(0, 1 - cycle_duration)

            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=sleep_time
                )
            except asyncio.TimeoutError:
                pass


try:
    asyncio.run(main())

except KeyboardInterrupt:

    print("Shutdown signal received...")
    print("Graceful shutdown completed.")