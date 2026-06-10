import time
import asyncio
import aiohttp
import signal

from database import app_endpoints

from prometheus_client import start_http_server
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

endpoint_cache=[]
async def reload_endpoints_once():

    rows = app_endpoints()

    new_cache = []

    for row in rows:

        new_cache.append({
            "id": row[0],
            "company_name": row[1],
            "endpoint_name": row[2],
            "endpoint_url": row[3],
            "frequency_seconds": row[4]
        })

    endpoint_cache.clear()
    endpoint_cache.extend(new_cache)

    print(f"Reloaded {len(endpoint_cache)} endpoints")


async def reload_endpoints():

    while not shutdown_event.is_set():
        await reload_endpoints_once()
        try:
            await asyncio.wait_for(
            shutdown_event.wait(),
            timeout=30
            )
        except asyncio.TimeoutError:
            pass

shutdown_event=asyncio.Event()

def shutdown():

    print("Shutdown signal received...")

    shutdown_event.set()

async def probe(session,endpoint):
    company_name = endpoint["company_name"]
    endpoint_name = endpoint["endpoint_name"]
    endpoint_url = endpoint["endpoint_url"]
    try:
        start=time.perf_counter()
        async with session.get(endpoint_url) as response:

            REQUESTS.labels(
                company_name=company_name,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url,
                status=str(response.status),
                reason=response.reason
            ).inc()

            content = await response.read()
            payload_size = len(content)

            PAYLOAD_SIZE.labels(
                company_name=company_name,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url
            ).observe(payload_size)

            print(f"Company: {company_name}")
            print(f"Endpoint: {endpoint_name}")
            print(f"URL: {endpoint_url}")
            print(f"Status: {response.status}" )
            
            end=time.perf_counter()
            latency_ms = (end - start) * 1000
            print(f"Latency: {latency_ms}" )

            LATENCY.labels(
                company_name=company_name,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url
            ).observe(latency_ms)

            LAST_PROBE_TIMESTAMP.labels(
                company_name=company_name,
                endpoint_name=endpoint_name,
                endpoint_url=endpoint_url
            ).set(time.time())

    except Exception as e:
        ERRORS.labels(
            company_name=company_name,
            endpoint_name=endpoint_name,
            endpoint_url=endpoint_url
        ).inc()
        print(f"Company: {company_name}")
        print(f"Endpoint: {endpoint_name}")
        print(f"URL: {endpoint_url}")
        print(f"ERROR: {e}")

    print("-------------")



async def main():
    print("Starting...")

    loop = asyncio.get_running_loop()
    try:
        loop.add_signal_handler(
            signal.SIGINT,
            shutdown
        )

        loop.add_signal_handler(
            signal.SIGTERM,
            shutdown
        )
    except NotImplementedError:
        pass


    start_http_server(8000)
    timeout = aiohttp.ClientTimeout(total=5)

    async with aiohttp.ClientSession(timeout=timeout) as session:

        await reload_endpoints_once()
        reload_task = asyncio.create_task(
            reload_endpoints()
        )

        while not shutdown_event.is_set():

            tasks = []
            for endpoint in endpoint_cache:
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

    reload_task.cancel()
    try:
        await reload_task
    except asyncio.CancelledError:
        pass


try:
    asyncio.run(main())

except KeyboardInterrupt:

    print("Shutdown signal received...")
    print("Graceful shutdown completed.")