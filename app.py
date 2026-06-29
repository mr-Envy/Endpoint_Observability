import time
import asyncio
import aiohttp
import signal
import os
import redis.asyncio as redis

from database import app_endpoints

from prometheus_client import start_http_server

from metrics import REQUESTS
from metrics import PAYLOAD_SIZE
from metrics import LATENCY
from metrics import ERRORS
from metrics import LAST_PROBE_TIMESTAMP
from metrics import QUEUE_SIZE
from metrics import QUEUE_UTILIZATION

redis_client = redis.Redis(
    host="redis",
    port=6379,
    decode_responses=True
)

redis_queue = asyncio.Queue(maxsize=100000)


failure_count={}
circuit_open_until={}

FAILURE_THRESHOLD=5
COOLDOWN_SECONDS=60

MAX_CONCURRENT_PROBES = int(
    os.getenv(
        "MAX_CONCURRENT_PROBES",
        12000
    )
)

MAX_RETRIES=3
RETRY_DELAY_SECONDS=0.1 

endpoint_cache=[]

endpoint_map = {}

async def reload_endpoints_once():

    rows = app_endpoints()

    endpoint_cache[:] = [

    {
        "id": row[0],
        "company_name": row[1],
        "endpoint_name": row[2],
        "endpoint_url": row[3],
        "frequency_seconds": row[4]
    }
        for row in rows
    ]
    endpoint_map.clear()
    for endpoint in endpoint_cache:
        endpoint_map[endpoint["id"]] = endpoint
        
        # Pre-cache Prometheus label-specific metric objects to avoid CPU-heavy lookups
        c_name = endpoint["company_name"]
        e_name = endpoint["endpoint_name"]
        e_url = endpoint["endpoint_url"]
        
        endpoint["metric_latency"] = LATENCY.labels(
            company_name=c_name,
            endpoint_name=e_name,
            endpoint_url=e_url
        )
        endpoint["metric_payload"] = PAYLOAD_SIZE.labels(
            company_name=c_name,
            endpoint_name=e_name,
            endpoint_url=e_url
        )
        endpoint["metric_errors"] = ERRORS.labels(
            company_name=c_name,
            endpoint_name=e_name,
            endpoint_url=e_url
        )
        endpoint["metric_last_probe"] = LAST_PROBE_TIMESTAMP.labels(
            company_name=c_name,
            endpoint_name=e_name,
            endpoint_url=e_url
        )
        endpoint["metric_requests_cache"] = {}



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

work_queue = asyncio.Queue(maxsize=100000)
next_run = {}




async def worker(session):
    while not shutdown_event.is_set():
        endpoint_id = await work_queue.get()
        endpoint = endpoint_map.get(endpoint_id)
        if endpoint is None:
            work_queue.task_done()
            continue

        try:
            await probe(session, endpoint)
        finally:
            work_queue.task_done()





async def probe(session,endpoint):
    
    company_name = endpoint["company_name"]
    endpoint_name = endpoint["endpoint_name"]
    endpoint_url = endpoint["endpoint_url"]
    endpoint_id = endpoint["id"]
    
    # Fix time mismatch: use time.time() consistently instead of time.monotonic()
    circuit_time = time.time()
    if endpoint_id in circuit_open_until:
        if circuit_time < circuit_open_until[endpoint_id]:
            return
        else:   
            del circuit_open_until[endpoint_id] 
            failure_count[endpoint_id] = 0
            
    for attempt in range(MAX_RETRIES):
        try:
            start=time.perf_counter()
            async with session.get(endpoint_url) as response:
                status_str = str(response.status)
                reason_str = response.reason or ""
                cache_key = (status_str, reason_str)
                
                # Get or create the cached requests counter to avoid labels() lookup overhead
                req_counter = endpoint["metric_requests_cache"].get(cache_key)
                if req_counter is None:
                    req_counter = REQUESTS.labels(
                        company_name=company_name,
                        endpoint_name=endpoint_name,
                        endpoint_url=endpoint_url,
                        status=status_str,
                        reason=reason_str
                    )
                    endpoint["metric_requests_cache"][cache_key] = req_counter
                req_counter.inc()
                
                if response.status >= 400:
                    if response.status >= 500  and attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAY_SECONDS)
                        continue
                    failure_count[endpoint_id]=(  failure_count.get(endpoint_id,0)+1)
                    if failure_count[endpoint_id]>=FAILURE_THRESHOLD and endpoint_id not in circuit_open_until:
                        circuit_open_until[endpoint_id]=time.time()+COOLDOWN_SECONDS
                else:
                    failure_count[endpoint_id]=0
                content = await response.read()
                payload_size = len(content)
                endpoint["metric_payload"].observe(payload_size)
                
                end=time.perf_counter()
                latency_ms = (end - start) * 1000
                
                endpoint["metric_latency"].observe(latency_ms)
                endpoint["metric_last_probe"].set(time.time())

                # Put onto in-memory queue to batch/pipeline Redis writes
                redis_queue.put_nowait({
                    "company_name": company_name,
                    "endpoint_name": endpoint_name,
                    "status_code": response.status,
                    "latency_ms": latency_ms,
                    "payload_size": payload_size,
                    "timestamp": time.time()
                })
                
                break
        except Exception as e:
            if attempt<MAX_RETRIES-1:
                await asyncio.sleep(RETRY_DELAY_SECONDS)
                continue
            failure_count[endpoint_id] = (failure_count.get(endpoint_id, 0) + 1)
            if failure_count[endpoint_id] >= FAILURE_THRESHOLD and endpoint_id not in circuit_open_until:
                circuit_open_until[endpoint_id]=(time.time()+COOLDOWN_SECONDS)
            endpoint["metric_errors"].inc()
            
            # Log failed probe to Redis with status_code=0 and latency=0
            redis_queue.put_nowait({
                "company_name": company_name,
                "endpoint_name": endpoint_name,
                "status_code": 0,
                "latency_ms": 0.0,
                "payload_size": 0,
                "timestamp": time.time()
            })


async def redis_writer():
    """Background worker that pipelines Redis XADD commands in batches."""
    print("Redis writer task started...")
    while not shutdown_event.is_set() or not redis_queue.empty():
        batch = []
        try:
            # Wait up to 1 second for a new item
            item = await asyncio.wait_for(redis_queue.get(), timeout=1.0)
            batch.append(item)
            redis_queue.task_done()
            
            # Drain as many items as possible up to 1000 items
            while len(batch) < 1000:
                try:
                    item = redis_queue.get_nowait()
                    batch.append(item)
                    redis_queue.task_done()
                except asyncio.QueueEmpty:
                    break
        except asyncio.TimeoutError:
            continue
        
        if batch:
            try:
                async with redis_client.pipeline(transaction=False) as pipe:
                    for item in batch:
                        pipe.xadd(
                            "probe_results",
                            item,
                            maxlen=1000000,
                            approximate=True
                        )
                    await pipe.execute()
            except Exception as e:
                print(f"Error writing to Redis pipeline: {e}")
    print("Redis writer task stopped.")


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
    connector = aiohttp.TCPConnector(
    limit=2000,
    limit_per_host=500,
    ttl_dns_cache=300
    )
    
    async with aiohttp.ClientSession(timeout=timeout,connector=connector) as session:

        await reload_endpoints_once()

        for endpoint in endpoint_cache:
            next_run[endpoint["id"]] = time.time()

        reload_task = asyncio.create_task(
            reload_endpoints()
        )
        
        redis_writer_task = asyncio.create_task(
            redis_writer()
        )
        
        workers = [
        asyncio.create_task(worker(session))
        for _ in range(MAX_CONCURRENT_PROBES)
        ]

        while not shutdown_event.is_set():

            now = time.time()
            queue_usage = work_queue.qsize() / work_queue.maxsize
            QUEUE_SIZE.set(work_queue.qsize())
            QUEUE_UTILIZATION.set(queue_usage * 100)

            for endpoint in endpoint_cache:
                endpoint_id = endpoint["id"]

                if endpoint_id not in next_run:
                    next_run[endpoint_id] = now

                if now >= next_run[endpoint_id]:
                    try:
                        work_queue.put_nowait(endpoint_id)
                        next_run[endpoint_id] = now + endpoint["frequency_seconds"]
                    except asyncio.QueueFull:
                        pass
            
            await asyncio.sleep(1)

        print("Shutdown initiated. Cancelling workers...")
        for w in workers:
            w.cancel()

        await asyncio.gather(
            *workers,
            return_exceptions=True
            )
            
        print("Workers stopped. Waiting for Redis writer to drain remaining metrics...")
        await redis_writer_task
        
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