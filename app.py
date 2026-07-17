import time
import asyncio
import aiohttp
import signal
import os
from datetime import datetime, UTC,timedelta
import json
import redis.asyncio as redis
import re

from database import app_endpoints,update_oauth2_token, initialize_database as init_sqlite_db
from database import get_probe_chains
from database import get_probe_chain_steps

init_sqlite_db()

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

VARIABLE_PATTERN=re.compile(r"\{\{(.*?)\}\}")

endpoint_cache=[]
endpoint_map = {}

probe_chain_cache=[]
probe_chain_map = {}
sequenced_endpoint_ids = set()

def extract_json_value(data, path):
    value = data
    clean_path = path.replace("$.", "").lstrip("$").lstrip(".")

    for key in clean_path.split("."):
        if not key:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"'{key}' is not an object")

        if key not in value:
            raise ValueError(
                f"JSON path '{path}' not found."
            )

        value = value[key]

    return value

async def prepare_request(session,endpoint):
    headers = endpoint["headers"].copy()
    auth = None
    expired = False
    
    auth_type = endpoint["auth_type"]
    encrypted_token = endpoint["encrypted_token"]
    client_id = endpoint["client_id"]
    client_secret = endpoint["client_secret"]
    refresh_token = endpoint["refresh_token"]
    token_url = endpoint["token_url"]
    expires_at = endpoint["expires_at"]
    api_key_header = endpoint["api_key_header"]
    endpoint_name = endpoint["endpoint_name"]


    if expires_at:
        try:
            expiry = datetime.fromisoformat(expires_at)

            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=UTC)

            expired = datetime.now(UTC) >= (expiry - timedelta(minutes=5))
        except ValueError:
            expired = True


    if auth_type == "bearer":
        if not encrypted_token:
            raise ValueError("Bearer token is missing.")
        
        headers["Authorization"]=(f"Bearer {encrypted_token}")
    
    elif auth_type == "oauth2":

        if endpoint["token_id"] is None:
            raise ValueError("OAuth2 endpoint has no associated token.")
        
        if expired:
            if not token_url:
                raise ValueError("OAuth2 token URL is missing.")
            
            if not client_id:
                raise ValueError("Client ID missing.")

            if not client_secret:
                raise ValueError("Client Secret missing.")

            try:
                token_data=await refresh_oauth2_token(session,endpoint)
            except Exception:
                raise

            encrypted_token = token_data["access_token"]
            refresh_token = token_data["refresh_token"]
            expires_at = token_data["expires_at"]

            endpoint["encrypted_token"] = encrypted_token
            endpoint["refresh_token"] = refresh_token
            endpoint["expires_at"] = expires_at

            update_oauth2_token(
                endpoint["token_id"],
                encrypted_token,
                refresh_token,
                expires_at
            )
            
        elif not encrypted_token:
            raise ValueError("OAuth2 token is missing.")

        headers["Authorization"]=(f"Bearer {encrypted_token}")

    elif auth_type == "basic":
        if not client_id or not client_secret:
            raise ValueError(f"Basic authentication credentials are missing for endpoint {endpoint_name}.")

        auth=aiohttp.BasicAuth(login=client_id,password=client_secret)

    elif auth_type == "api_key":
        if not encrypted_token:
            raise ValueError(f"API key is missing for {endpoint_name}")
        
        if not api_key_header:
            raise ValueError(f"API Key header is missing for {endpoint_name}")
        
        headers[api_key_header]=encrypted_token

    return headers, auth

async def reload_endpoints_once():

    rows = app_endpoints()

    endpoint_cache[:] = [

    {
        "id": row[0],
        "company_name": row[1],
        "endpoint_name": row[2],
        "endpoint_url": row[3],
        "frequency_seconds": row[4],

        "method": row[5].upper(),
        "headers": json.loads(row[6]) if row[6] else {},
        "request_body": json.loads(row[7]) if row[7] else None,
        "timeout": aiohttp.ClientTimeout(total=row[8]),
        "auth_type": row[9].lower() if row[9] else "none",
        "enabled": bool(row[10]),

        "token_id": row[11],

        "encrypted_token": row[12],
        "refresh_token": row[13],
        "client_id": row[14],
        "client_secret": row[15],
        "token_url": row[16],
        "expires_at": row[17],
        "api_key_header": row[18]
    }
        for row in rows
    ]
    
    endpoint_map.clear()
    for endpoint in endpoint_cache:
        if not endpoint["enabled"]:
            continue

        endpoint_map[endpoint["id"]] = endpoint
        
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

def substitute_variables(value, variables):
    if isinstance(value, str):
        def replace(match):
            variable=match.group(1).strip()

            if variable not in variables:
                raise ValueError(f"Variable '{variable}' not found")
            
            return str(variables[variable])
    
        return VARIABLE_PATTERN.sub(replace,value)
    elif isinstance(value,dict):
        return{
            key: substitute_variables(val,variables)
            for key, val in value.items()
        }
    elif isinstance(value,list):
        return[
            substitute_variables(item,variables)
            for item in value
        ]
    else:
        return value

async def reload_probe_chains_once():
    global sequenced_endpoint_ids
    chains = get_probe_chains()

    probe_chain_cache.clear()
    probe_chain_map.clear()
    sequenced_endpoint_ids.clear()

    for chain in chains:

        if not chain[4]:
            continue

        steps = get_probe_chain_steps(chain[0])

        chain_data = {
            "id": chain[0],
            "company_id": chain[1],
            "chain_name": chain[2],
            "frequency_seconds": chain[3],
            "enabled": bool(chain[4]),
            "steps": []
        }

        for step in steps:
            endpoint = endpoint_map.get(step[3])

            if endpoint is None:
                print(
                    f"Skipping missing endpoint {step[3]} "
                    f"in chain {chain[2]}"
                )
                continue
            
            sequenced_endpoint_ids.add(step[3])
            chain_data["steps"].append({
                "id": step[0],
                "step_number": step[2],
                "endpoint": endpoint,
                "extract_json_path": step[4],
                "store_as": step[5]
            })

        if chain_data["steps"]:
            probe_chain_cache.append(chain_data)
            probe_chain_map[chain_data["id"]] = chain_data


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

async def reload_probe_chains():
    while not shutdown_event.is_set():
        await reload_probe_chains_once()
        try:
            await asyncio.wait_for(
                shutdown_event.wait(),
                timeout=30
            )
        except asyncio.TimeoutError:
            pass

def shutdown():

    print("Shutdown signal received...")

    shutdown_event.set()

work_queue = asyncio.Queue(maxsize=100000)
next_run = {}
next_chain_run = {}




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


async def refresh_oauth2_token(session, endpoint):
    refresh_token = endpoint["refresh_token"]
    token_url = endpoint["token_url"]
    client_id = endpoint["client_id"]
    client_secret = endpoint["client_secret"]
    async with session.post(token_url,data={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "client_secret": client_secret,
    },
    )as response:
        if response.status != 200:
            text = await response.text()
            raise ValueError(f"OAuth2 token refresh failed ({response.status}): {text}.")
        data=await response.json()

        if "access_token" not in data or data.get("token_type", "").lower() != "bearer":
            raise ValueError("Invalid OAuth2 token response.")

    access_token = data["access_token"]
    expires_in = data.get("expires_in",3600)
    new_refresh_token=data.get("refresh_token",refresh_token)
    new_expiry=(datetime.now(UTC)+timedelta(seconds=expires_in)).isoformat()

    return {
    "access_token": access_token,
    "refresh_token": new_refresh_token,
    "expires_at": new_expiry
}

async def execute_probe_chain(session, chain):
    variables = {}

    for step in chain["steps"]:
        endpoint = step["endpoint"]

        try:
            response_json = await execute_chain_step(
                session,
                endpoint,
                variables
            )

        except Exception as e:
            print(
                f"Chain {chain['chain_name']} failed on "
                f"step {step['step_number']}: {e}"
            )
            return None

        if step["extract_json_path"] and step["store_as"]:
            value = extract_json_value(
                response_json,
                step["extract_json_path"]
            )
            variables[step["store_as"]] = value

    return variables

async def execute_chain_step(session,endpoint,variables):
    headers, auth = await prepare_request(session, endpoint)
    headers = substitute_variables(headers, variables)
    url = substitute_variables(
        endpoint["endpoint_url"],
        variables
    )
    body = substitute_variables(
        endpoint["request_body"],
        variables
    )
    method = endpoint["method"]
    timeout = endpoint["timeout"]

    company_name = endpoint["company_name"]
    endpoint_name = endpoint["endpoint_name"]
    endpoint_id = endpoint["id"]

    start = time.perf_counter()
    status_code = 0
    payload_size = 0
    response_json = {}

    try:
        request_kwargs = {
            "method": method,
            "url": url,
            "headers": headers,
            "timeout": timeout,
            "auth": auth
        }
        if method in ("POST", "PUT", "PATCH"):
            request_kwargs["json"] = body

        async with session.request(**request_kwargs) as response:
            status_code = response.status
            status_str = str(status_code)
            reason_str = response.reason or ""
            cache_key = (status_str, reason_str)

            req_counter = endpoint["metric_requests_cache"].get(cache_key)
            if req_counter is None:
                req_counter = REQUESTS.labels(
                    company_name=company_name,
                    endpoint_name=endpoint_name,
                    endpoint_url=url,
                    status=status_str,
                    reason=reason_str
                )
                endpoint["metric_requests_cache"][cache_key] = req_counter
            req_counter.inc()

            response.raise_for_status()
            content = await response.read()
            payload_size = len(content)
            endpoint["metric_payload"].observe(payload_size)

            try:
                response_json = json.loads(content)
            except Exception:
                response_json = {}

            failure_count[endpoint_id] = 0

    except Exception as e:
        endpoint["metric_errors"].inc()
        failure_count[endpoint_id] = failure_count.get(endpoint_id, 0) + 1
        if failure_count[endpoint_id] >= FAILURE_THRESHOLD and endpoint_id not in circuit_open_until:
            circuit_open_until[endpoint_id] = time.time() + COOLDOWN_SECONDS

        redis_queue.put_nowait({
            "company_name": company_name,
            "endpoint_name": endpoint_name,
            "status_code": 0,
            "latency_ms": 0.0,
            "payload_size": 0,
            "timestamp": time.time()
        })
        raise

    end = time.perf_counter()
    latency_ms = (end - start) * 1000

    endpoint["metric_latency"].observe(latency_ms)
    endpoint["metric_last_probe"].set(time.time())

    redis_queue.put_nowait({
        "company_name": company_name,
        "endpoint_name": endpoint_name,
        "status_code": status_code,
        "latency_ms": latency_ms,
        "payload_size": payload_size,
        "timestamp": time.time()
    })

    return response_json

async def probe(session,endpoint):
    
    company_name = endpoint["company_name"]
    endpoint_name = endpoint["endpoint_name"]
    endpoint_url = endpoint["endpoint_url"]
    endpoint_id = endpoint["id"]
    method = endpoint["method"]
    request_body=endpoint["request_body"]
    request_timeout = endpoint["timeout"]

    circuit_time = time.time()
    if endpoint_id in circuit_open_until:
        if circuit_time < circuit_open_until[endpoint_id]:
            return
        else:   
            del circuit_open_until[endpoint_id] 
            failure_count[endpoint_id] = 0
        
    headers, auth = await prepare_request(session, endpoint)
            
    for attempt in range(MAX_RETRIES):
        try:
            start=time.perf_counter()
            request_kwargs = {
            "method": method,
            "url": endpoint_url,
            "headers": headers,
            "timeout": request_timeout,
            "auth": auth
            }
            if method in ("POST", "PUT", "PATCH"):
                request_kwargs["json"] = request_body
            async with session.request(**request_kwargs) as response:
                status_str = str(response.status)
                reason_str = response.reason or ""
                cache_key = (status_str, reason_str)
                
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
            item = await asyncio.wait_for(redis_queue.get(), timeout=1.0)
            batch.append(item)
            redis_queue.task_done()
            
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
        await reload_probe_chains_once()

        for endpoint in endpoint_cache:
            next_run[endpoint["id"]] = time.time()

        for chain in probe_chain_cache:
            next_chain_run[chain["id"]] = time.time()

        reload_task = asyncio.create_task(
            reload_endpoints()
        )
        reload_chain_task = asyncio.create_task(
            reload_probe_chains()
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
                if not endpoint["enabled"]:
                    continue
                endpoint_id = endpoint["id"]

                # Skip if part of a chain sequence!
                if endpoint_id in sequenced_endpoint_ids:
                    continue

                if endpoint_id not in next_run:
                    next_run[endpoint_id] = now

                if now >= next_run[endpoint_id]:
                    try:
                        work_queue.put_nowait(endpoint_id)
                        next_run[endpoint_id] = now + endpoint["frequency_seconds"]
                    except asyncio.QueueFull:
                        pass

            for chain in probe_chain_cache:

                chain_id = chain["id"]

                if chain_id not in next_chain_run:
                    next_chain_run[chain_id] = now

                if now >= next_chain_run[chain_id]:
                    asyncio.create_task(
                        execute_probe_chain(session, chain)
                    )

                    next_chain_run[chain_id] = (
                        now + chain["frequency_seconds"]
                    )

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
    reload_chain_task.cancel()
    try:
        await asyncio.gather(
        reload_task,
        reload_chain_task,
        return_exceptions=True
        )
    except asyncio.CancelledError:
        pass


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Shutdown signal received...")
        print("Graceful shutdown completed.")