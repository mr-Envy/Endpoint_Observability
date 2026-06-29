from fastapi import FastAPI
from fastapi import HTTPException

from urllib.parse import urlparse

from database import create_company
from database import create_endpoint
from database import get_companies
from database import get_endpoints
from database import delete_endpoint
from database import delete_company
from database import update_company
from database import update_endpoint
from database import is_duplicate_endpoint
from database import log_audit
from database import get_audit_logs

from metrics import INGESTION_LAG
from metrics import INGESTION_ERRORS
from prometheus_client import start_http_server


from contextlib import asynccontextmanager
import asyncio
import time

from timescale_database import initialize_database
from timescale_database import refresh_materialized_views
from timescale_database import initialize_pool
from timescale_database import insert_probe_result_buffered
from timescale_database import flush_probe_buffer
from timescale_database import create_hypertable
from timescale_database import create_continuous_aggregate
from timescale_database import create_hourly_latency_view
from timescale_database import create_error_counts_view
from timescale_database import create_prepared_queries
import redis.asyncio as redis

redis_client = redis.Redis(
    host="redis",
    port=6379,
    decode_responses=True
)

start_http_server(8003)

async def refresh_views_loop():
    while True:
        try:
            await asyncio.to_thread(refresh_materialized_views)
        except Exception as e:
            print(f"Refresh failed: {e}")

        await asyncio.sleep(300) 


async def consume_probe_results():
    
    last_id = "0"
    last_flush = time.monotonic()
    while True:
        messages = await redis_client.xread(
            {"probe_results": last_id},
            count=1000,
            block=5000
        )
        
        if not messages:
            if time.monotonic() - last_flush > 1:
                await asyncio.to_thread(flush_probe_buffer)
                last_flush = time.monotonic()
            continue
        
        for stream, entries in messages:
            for message_id, data in entries:
                try:
                    insert_probe_result_buffered(
                            data["company_name"],
                            data["endpoint_name"],
                            int(data["status_code"]),
                            float(data["latency_ms"]),
                            int(data["payload_size"])
                            )
                    lag_seconds = time.time() - float(data["timestamp"])
                    INGESTION_LAG.observe(lag_seconds)
                except Exception:
                    INGESTION_ERRORS.inc()
                finally:
                    # ALWAYS advance last_id to prevent infinite loops on malformed entries
                    last_id = message_id
                
        if time.monotonic() - last_flush > 1:
            await asyncio.to_thread(flush_probe_buffer)
            last_flush = time.monotonic()

              

def is_valid_url(url):
    parsed=urlparse(url)
    return all([
        parsed.scheme in ["http", "https"],
        parsed.netloc
    ])

@asynccontextmanager
async def lifespan(app: FastAPI):
    

    for attempt in range(10):

        try:
            initialize_pool()
            initialize_database()
            
            create_hypertable()
            create_continuous_aggregate()
            create_hourly_latency_view()
            create_error_counts_view()
            create_prepared_queries()

            print("TimescaleDB initialized")
            break

        except Exception as e:
            print(
                f"Waiting for TimescaleDB... "
                f"Attempt {attempt + 1}/10"
            )
            print(e)    
            await asyncio.sleep(5)

    refresh_task = asyncio.create_task(refresh_views_loop())
    consumer_task = asyncio.create_task(consume_probe_results())

    yield
    flush_probe_buffer()
    await asyncio.sleep(1)
    refresh_task.cancel()
    consumer_task.cancel()

    try:
        await refresh_task
    except asyncio.CancelledError:
        pass

    try:
        await consumer_task
    except asyncio.CancelledError:
        pass

app = FastAPI(lifespan=lifespan)

@app.get("/")
def home():
    return{"endpoint":"Endpoint Observability API"}

@app.get("/audit-logs")
def read_audit_logs():
    return get_audit_logs()

@app.get("/companies")
def read_companies():
    return get_companies()

@app.get("/endpoints")
def read_endpoints():
    return get_endpoints()

@app.post("/companies")
def add_company(name: str):
    create_company(name)
    log_audit("admin","CREATE_COMPANY",f"Company Created: {name}")
    
    return {
        "message":"Company Created Successfully"
    }

@app.post("/endpoints")
def add_endpoint(company_id: int,endpoint_name: str,endpoint_url: str,frequency_seconds: int):

    if not is_valid_url(endpoint_url):
        raise HTTPException(
            status_code=400,
            detail="Invalid URL"
        )
    
    if is_duplicate_endpoint(endpoint_url):
        raise HTTPException(
            status_code=400,
            detail="URL already exists"
        )

    if frequency_seconds<1 or frequency_seconds>3600:
        raise HTTPException(
            status_code=400,
            detail="Frequency Seconds must be between 1 and 3600 seconds"
        )
    
    create_endpoint(company_id,endpoint_name,endpoint_url,frequency_seconds)
    log_audit("admin","CREATE_ENDPOINT",f"Endpoint Created: {endpoint_name}")
    
    return {
        "message":"Endpoint Created Successfully"
    }

@app.delete("/endpoints/{endpoint_id}")
def remove_endpoint(endpoint_id: int):
    delete_endpoint(endpoint_id)
    log_audit("admin","DELETE_ENDPOINT",f"Endponit Deleted: {endpoint_id}")
    return{
        "message":"Endpoint removed Successfully"
    }

@app.delete("/companies/{company_id}")
def remove_company(company_id: int):
    delete_company(company_id)
    log_audit("admin","DELETE_COMPANY",f"Company Deleted: {company_id}")
    return{
        "message":"Company removed Successfully"
    }

@app.put("/companies/{company_id}")
def modify_company(company_id: int,company_name: str):
    update_company(company_id,company_name)
    log_audit("admin","UPDATE_COMPANY",f"Company Updated: {company_id}")
    return{
        "message":"Company Updated Successfully"
    }

@app.put("/endpoints/{endpoint_id}")
def modify_endpoint(endpoint_id: int,company_id: int,endpoint_name: str,endpoint_url: str,frequency_seconds: int):

    if not is_valid_url(endpoint_url):
        raise HTTPException(
            status_code=400,
            detail="Invalid URL"
        )

    if frequency_seconds<1 or frequency_seconds>3600:
        raise HTTPException(
            status_code=400,
            detail="Frequency Seconds must be between 1 and 3600 seconds"
        )
    
    update_endpoint(endpoint_id,company_id,endpoint_name,endpoint_url,frequency_seconds)
    log_audit("admin","UPDATE_ENDPOINT",f"Endpoint Updated: {endpoint_id}")
    return{
        "message":"Endpoint Updated Successfully"
    }



