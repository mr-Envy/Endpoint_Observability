from fastapi import FastAPI, HTTPException, Header, Cookie, Depends, Response, Request, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from urllib.parse import urlparse
import jwt
import os
from datetime import datetime, timedelta, UTC
from typing import Optional

from database import (
    create_company, create_endpoint, get_companies, get_company_by_id,
    get_endpoints, get_endpoint_by_id, delete_endpoint, delete_company,
    update_company, update_endpoint, is_duplicate_endpoint, log_audit,
    get_audit_logs, create_token, get_tokens, get_token_by_id, update_token,
    delete_token, create_probe_chain, get_probe_chains, get_probe_chain_by_id,
    update_probe_chain, delete_probe_chain, create_probe_chain_step,
    get_probe_chain_steps, get_probe_chain_step_by_id, update_probe_chain_step,
    delete_probe_chain_step, get_user_by_username, verify_password,
    get_all_probe_chain_steps, initialize_database as init_sqlite_db
)

from metrics import INGESTION_LAG, INGESTION_ERRORS
from prometheus_client import start_http_server

SECRET_KEY = os.getenv("JWT_SECRET", "default-jwt-secret-key-12345-super-secret-key-32bytes")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": int(expire.timestamp())})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_access_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None

def get_current_user(authorization: Optional[str] = Header(None), token: Optional[str] = Cookie(None)):
    token_str = None
    if authorization and authorization.startswith("Bearer "):
        token_str = authorization.split(" ")[1]
    elif token:
        token_str = token

    if not token_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    payload = verify_access_token(token_str)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid token"
        )
    
    username = payload.get("sub")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )
        
    user = get_user_by_username(username)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
        
    return {
        "id": user[0],
        "username": user[1],
        "role": user[3],
        "company_id": user[4]
    }


from contextlib import asynccontextmanager
from typing import Optional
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
from timescale_database import get_weekly_sla_report_data, check_alert_conditions, get_latest_endpoint_metrics
import redis.asyncio as redis

VALID_AUTH_TYPES = [
    "none",
    "bearer",
    "api_key",
    "basic",
    "oauth2"
]

VALID_METHODS = [
    "GET",
    "POST",
    "PUT",
    "DELETE",
    "PATCH",
    "HEAD",
    "OPTIONS"
]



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

              

async def evaluate_alert_rules_loop():
    while True:
        try:
            alerts = await asyncio.to_thread(check_alert_conditions)
            for alert in alerts:
                company, endpoint, p95 = alert
                details = f"Alert: Endpoint {endpoint} (Company {company}) has p95 latency > 1s ({p95:.2f}ms) for 5 min"
                print(f"ALERT DETECTED: {details}", flush=True)
                log_audit("system", "ALERT_FIRED", details)
        except Exception as e:
            print(f"Alert evaluation failed: {e}")
        await asyncio.sleep(60)

def is_valid_url(url):
    parsed=urlparse(url)
    return all([
        parsed.scheme in ["http", "https"],
        parsed.netloc
    ])

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize SQLite database and seed default users/companies
    init_sqlite_db()
    
    if os.getenv("BYPASS_TIMESCALE") == "true":
        yield
        return
        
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
    alert_task = asyncio.create_task(evaluate_alert_rules_loop())

    yield
    flush_probe_buffer()
    await asyncio.sleep(1)
    refresh_task.cancel()
    consumer_task.cancel()
    alert_task.cancel()

    try:
        await refresh_task
    except asyncio.CancelledError:
        pass

    try:
        await consumer_task
    except asyncio.CancelledError:
        pass

    try:
        await alert_task
    except asyncio.CancelledError:
        pass

app = FastAPI(lifespan=lifespan)

# Mount frontend static files
app.mount("/static", StaticFiles(directory="frontend"), name="static")

@app.get("/")
def serve_ui():
    return FileResponse("frontend/index.html")

@app.get("/robots.txt")
def serve_robots():
    return FileResponse("frontend/robots.txt")

# Authentication Routes
@app.post("/login")
async def login(request: Request, response: Response):
    try:
        body = await request.json()
        username = body.get("username")
        password = body.get("password")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password are required")

    user = get_user_by_username(username)
    if not user or not verify_password(password, user[2]):
        raise HTTPException(status_code=401, detail="Incorrect username or password")

    token = create_access_token({"sub": username})

    response.set_cookie(
        key="token",
        value=token,
        httponly=True,
        max_age=3600 * 24, # 1 day
        samesite="lax"
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user[1],
        "role": user[3],
        "company_id": user[4]
    }

@app.post("/logout")
def logout(response: Response):
    response.delete_cookie("token")
    return {"message": "Logged out successfully"}

# SLA Report Endpoint
@app.get("/sla-report/download")
def download_sla_report(current_user: dict = Depends(get_current_user)):
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib import colors
        import io

        data = get_weekly_sla_report_data()
        
        if current_user["company_id"] is not None:
            data = [r for r in data if r["company_name"] == get_company_by_id(current_user["company_id"])[1]]

        pdf_buffer = io.BytesIO()
        doc = SimpleDocTemplate(pdf_buffer, pagesize=letter)
        story = []

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'TitleStyle',
            parent=styles['Heading1'],
            textColor=colors.HexColor("#1A202C"),
            spaceAfter=20
        )
        normal_style = styles['Normal']

        story.append(Paragraph("Weekly Endpoint SLA Report", title_style))
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        story.append(Spacer(1, 5))
        story.append(Paragraph(f"Generated by: {current_user['username']} ({current_user['role']})", normal_style))
        story.append(Spacer(1, 20))

        table_data = [["Company", "Endpoint", "Uptime %", "Avg Latency (ms)", "Max Latency (ms)"]]

        for row in data:
            table_data.append([
                row["company_name"],
                row["endpoint_name"],
                f"{row['uptime_pct']:.2f}%",
                f"{row['avg_latency']:.2f}",
                f"{row['max_latency']:.2f}"
            ])

        t = Table(table_data)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#2B6CB0")),
            ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('BOTTOMPADDING', (0,0), (-1,0), 8),
            ('GRID', (0,0), (-1,-1), 1, colors.HexColor("#E2E8F0")),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#F7FAFC")]),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0), (-1,0), 10),
        ]))

        story.append(t)
        doc.build(story)

        pdf_buffer.seek(0)
        
        return Response(
            content=pdf_buffer.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=sla_report.pdf"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"SLA report generation failed: {e}")

def check_write_permission(user: dict):
    if user["role"] == "read_only":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: Read-only user cannot modify resources"
        )

# CRUD: Audit Logs
@app.get("/audit-logs")
def read_audit_logs(current_user: dict = Depends(get_current_user)):
    logs = get_audit_logs()
    if current_user["company_id"] is not None:
        comp_name = get_company_by_id(current_user["company_id"])[1]
        logs = [l for l in logs if comp_name in str(l[4])]
    return logs

# CRUD: Companies
@app.get("/companies")
def read_companies(current_user: dict = Depends(get_current_user)):
    companies = get_companies()
    if current_user["company_id"] is not None:
        companies = [c for c in companies if c[0] == current_user["company_id"]]
    return [{"id": c[0], "name": c[1]} for c in companies]

@app.get("/companies/{company_id}")
def read_company_by_id(company_id: int, current_user: dict = Depends(get_current_user)):
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this company")
    company = get_company_by_id(company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    return {"id": company[0], "name": company[1]}

@app.post("/companies")
def add_company(name: str, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if not create_company(name):
        raise HTTPException(status_code=400, detail="Company already exists")
    log_audit(current_user["username"], "CREATE_COMPANY", f"Company Created: {name}")
    return {"message": "Company Created Successfully"}

@app.delete("/companies/{company_id}")
def remove_company(company_id: int, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    company = get_company_by_id(company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    delete_company(company_id)
    log_audit(current_user["username"], "DELETE_COMPANY", f"Company Deleted ID: {company_id}")
    return {"message": "Company Deleted Successfully"}

@app.put("/companies/{company_id}")
def modify_company(company_id: int, name: str, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    company = get_company_by_id(company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    update_company(company_id, name)
    log_audit(current_user["username"], "UPDATE_COMPANY", f"Company Name Updated: {name} (ID={company_id})")
    return {"message": "Company Name Updated Successfully"}

# CRUD: Tokens
@app.get("/tokens")
def read_tokens(current_user: dict = Depends(get_current_user)):
    tokens = get_tokens()
    if current_user["company_id"] is not None:
        tokens = [t for t in tokens if t[1] == current_user["company_id"]]
    return tokens

@app.get("/tokens/{token_id}")
def read_token_by_id(token_id: int, current_user: dict = Depends(get_current_user)):
    token = get_token_by_id(token_id)
    if token is None:
        raise HTTPException(status_code=404, detail="Token not found")
    if current_user["company_id"] is not None and token[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this token")
    return token

@app.post("/tokens")
def add_token(company_id: int, token_name: str, auth_type: str, encrypted_token: Optional[str] = "", refresh_token: Optional[str] = "", client_id: Optional[str] = "", client_secret: Optional[str] = "", token_url: Optional[str] = "", expires_at: Optional[str] = "", api_key_header: Optional[str] = "", current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Cannot create token for another company")
    auth_type = auth_type.lower()
    if auth_type not in VALID_AUTH_TYPES:
        raise HTTPException(status_code=400, detail="Invalid authentication type")
    if not create_token(company_id, token_name, auth_type, encrypted_token, refresh_token, client_id, client_secret, token_url, expires_at, api_key_header):
        raise HTTPException(status_code=400, detail="Token already exists")
    log_audit(current_user["username"], "CREATE_TOKEN", f"Token Created: {token_name} (Company ID={company_id})")
    return {"message": "Token Created Successfully"}

@app.delete("/tokens/{token_id}")
def remove_token(token_id: int, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    token = get_token_by_id(token_id)
    if token is None:
        raise HTTPException(status_code=404, detail="Token not found")
    if current_user["company_id"] is not None and token[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to delete this token")
    delete_token(token_id)
    log_audit(current_user["username"], "DELETE_TOKEN", f"Token Deleted ID: {token_id}")
    return {"message": "Token removed Successfully"}

@app.put("/tokens/{token_id}")
def modify_token(token_id: int, company_id: int, token_name: str, auth_type: str, encrypted_token: Optional[str] = "", refresh_token: Optional[str] = "", client_id: Optional[str] = "", client_secret: Optional[str] = "", token_url: Optional[str] = "", expires_at: Optional[str] = "", api_key_header: Optional[str] = "", current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Cannot edit token for another company")
    token = get_token_by_id(token_id)
    if token is None:
        raise HTTPException(status_code=404, detail="Token not found")
    if current_user["company_id"] is not None and token[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this token")
    update_token(company_id, token_name, auth_type, encrypted_token, refresh_token, client_id, client_secret, token_url, expires_at, api_key_header, token_id)
    log_audit(current_user["username"], "UPDATE_TOKEN", f"Token Updated: {token_name} (ID={token_id})")
    return {"message": "Token Updated Successfully"}

# CRUD: Endpoints
@app.get("/endpoints")
def read_endpoints(current_user: dict = Depends(get_current_user)):
    endpoints = get_endpoints()
    try:
        latest_metrics = get_latest_endpoint_metrics()
    except Exception as ex:
        print(f"Error fetching latest metrics: {ex}")
        latest_metrics = {}
        
    try:
        companies = get_companies()
        company_map = {c[0]: c[1] for c in companies}
    except Exception as ex:
        print(f"Error fetching companies: {ex}")
        company_map = {}
        
    enriched_endpoints = []
    for e in endpoints:
        comp_id = e[1]
        comp_name = company_map.get(comp_id, "")
        ep_name = e[2]
        
        status_code, latency_ms = latest_metrics.get((comp_name, ep_name), (None, None))
        
        e_list = list(e)
        e_list.append(status_code)
        e_list.append(latency_ms)
        enriched_endpoints.append(tuple(e_list))
        
    if current_user["company_id"] is not None:
        enriched_endpoints = [e for e in enriched_endpoints if e[1] == current_user["company_id"]]
    return enriched_endpoints

@app.get("/endpoints/{endpoint_id}")
def read_endpoint_by_id(endpoint_id: int, current_user: dict = Depends(get_current_user)):
    endpoint = get_endpoint_by_id(endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    if current_user["company_id"] is not None and endpoint[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this endpoint")
    return endpoint

@app.post("/endpoints")
def add_endpoint(company_id: int, endpoint_name: str, endpoint_url: str, frequency_seconds: int, method: str, headers: Optional[str] = "", request_body: Optional[str] = "", timeout_seconds: Optional[int] = 10, auth_type: Optional[str] = "none", token_id: Optional[int] = None, enabled: Optional[bool] = True, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Cannot create endpoint for another company")
    if is_duplicate_endpoint(endpoint_url):
        raise HTTPException(status_code=400, detail="Endpoint already exists")
    if not is_valid_url(endpoint_url):
        raise HTTPException(status_code=400, detail="Invalid URL format")
    if frequency_seconds < 1:
        raise HTTPException(status_code=400, detail="Frequency must be at least 1 second")
    method = method.upper()
    if method not in VALID_METHODS:
        raise HTTPException(status_code=400, detail="Invalid HTTP Method")
    
    create_endpoint(company_id, endpoint_name, endpoint_url, frequency_seconds, method, headers, request_body, timeout_seconds, auth_type, token_id, 1 if enabled else 0)
    log_audit(current_user["username"], "CREATE_ENDPOINT", f"Endpoint Created: {endpoint_name} (URL={endpoint_url})")
    return {"message": "Endpoint Created Successfully"}

@app.delete("/endpoints/{endpoint_id}")
def remove_endpoint(endpoint_id: int, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    endpoint = get_endpoint_by_id(endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    if current_user["company_id"] is not None and endpoint[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to delete this endpoint")
    delete_endpoint(endpoint_id)
    log_audit(current_user["username"], "DELETE_ENDPOINT", f"Endpoint Deleted ID: {endpoint_id}")
    return {"message": "Endpoint removed Successfully"}

@app.put("/endpoints/{endpoint_id}")
def modify_endpoint(endpoint_id: int, company_id: int, endpoint_name: str, endpoint_url: str, frequency_seconds: int, method: str, headers: Optional[str] = "", request_body: Optional[str] = "", timeout_seconds: Optional[int] = 10, auth_type: Optional[str] = "none", token_id: Optional[int] = None, enabled: Optional[bool] = True, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Cannot edit endpoint for another company")
    endpoint = get_endpoint_by_id(endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    if current_user["company_id"] is not None and endpoint[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this endpoint")
    if not is_valid_url(endpoint_url):
        raise HTTPException(status_code=400, detail="Invalid URL format")
    if frequency_seconds < 1:
        raise HTTPException(status_code=400, detail="Frequency must be at least 1 second")
    method = method.upper()
    if method not in VALID_METHODS:
        raise HTTPException(status_code=400, detail="Invalid HTTP Method")
        
    update_endpoint(endpoint_id, company_id, endpoint_name, endpoint_url, frequency_seconds, method, headers, request_body, timeout_seconds, auth_type, token_id, 1 if enabled else 0)
    log_audit(current_user["username"], "UPDATE_ENDPOINT", f"Endpoint Updated: {endpoint_name} (ID={endpoint_id})")
    return {"message": "Endpoint Updated Successfully"}

# CRUD: Probe Chains (Sequences)
@app.get("/probe_chains")
def read_probe_chains(current_user: dict = Depends(get_current_user)):
    chains = get_probe_chains()
    if current_user["company_id"] is not None:
        chains = [c for c in chains if c[1] == current_user["company_id"]]
    return chains

@app.get("/probe_chains/{chain_id}")
def read_probe_chain_by_id(chain_id: int, current_user: dict = Depends(get_current_user)):
    chain = get_probe_chain_by_id(chain_id)
    if chain is None:
        raise HTTPException(status_code=404, detail="Chain not found")
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this chain")
    return chain

@app.post("/probe_chains")
def add_probe_chain(company_id: int, chain_name: str, enabled: bool, frequency_seconds: int = 60, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Cannot create chain for another company")
    if not create_probe_chain(company_id, chain_name, enabled, frequency_seconds):
        raise HTTPException(status_code=400, detail="Chain already exists")
    log_audit(current_user["username"], "CREATE_PROBE_CHAIN", f"Chain Created: {chain_name} (Company ID={company_id})")
    return {"message": "Chain Created Successfully"}

@app.delete("/probe_chains/{chain_id}")
def remove_probe_chain(chain_id: int, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    chain = get_probe_chain_by_id(chain_id)
    if chain is None:
        raise HTTPException(status_code=404, detail="Chain not found")
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to delete this chain")
    delete_probe_chain(chain_id)
    log_audit(current_user["username"], "DELETE_PROBE_CHAIN", f"Chain Deleted: {chain_id}")
    return {"message": "Chain Deleted Successfully"}

@app.put("/probe_chains/{chain_id}")
def modify_probe_chain(chain_id: int, company_id: int, chain_name: str, enabled: bool, frequency_seconds: int = 60, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    if current_user["company_id"] is not None and company_id != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Cannot edit chain for another company")
    chain = get_probe_chain_by_id(chain_id)
    if chain is None:
        raise HTTPException(status_code=404, detail="Probe Chain not found")
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this chain")
    update_probe_chain(chain_id, company_id, chain_name, enabled, frequency_seconds)
    log_audit(current_user["username"], "UPDATE_PROBE_CHAIN", f"Chain Updated: {chain_name} (ID={chain_id})")
    return {"message": "Chain Updated Successfully"}

# CRUD: Probe Chain Steps
@app.get("/probe_chain_steps")
def read_all_probe_chain_steps(current_user: dict = Depends(get_current_user)):
    steps = get_all_probe_chain_steps()
    if current_user["company_id"] is not None:
        user_chains = [c[0] for c in get_probe_chains() if c[1] == current_user["company_id"]]
        steps = [s for s in steps if s[1] in user_chains]
    return steps

@app.get("/probe_chains/{chain_id}/steps")
def read_probe_chain_steps(chain_id: int, current_user: dict = Depends(get_current_user)):
    chain = get_probe_chain_by_id(chain_id)
    if chain is None:
        raise HTTPException(status_code=404, detail="Probe chain not found")
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this chain's steps")
    return get_probe_chain_steps(chain_id)

@app.get("/probe_chain_steps/{step_id}")
def read_probe_chain_step_by_id(step_id: int, current_user: dict = Depends(get_current_user)):
    step = get_probe_chain_step_by_id(step_id)
    if step is None:
        raise HTTPException(status_code=404, detail="Probe Chain Step not found")
    chain = get_probe_chain_by_id(step[1])
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to this step")
    return step

@app.post("/probe_chain_steps")
def add_probe_chain_step(chain_id: int, step_number: int, endpoint_id: int, extract_json_path: Optional[str] = "", store_as: Optional[str] = "", current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    chain = get_probe_chain_by_id(chain_id)
    if chain is None:
        raise HTTPException(status_code=404, detail="Chain not found")
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to add steps to this chain")
        
    if step_number < 1:
        raise HTTPException(status_code=400, detail="Step number must be at least 1")
    if not create_probe_chain_step(chain_id, step_number, endpoint_id, extract_json_path, store_as):
        raise HTTPException(status_code=400, detail="Chain Step already exists")
    log_audit(current_user["username"], "CREATE_PROBE_CHAIN_STEP", f"Chain: {chain_id} Step {step_number} Created")
    return {"message": "Chain Step Created Successfully"}

@app.delete("/probe_chain_steps/{step_id}")
def remove_probe_chain_step(step_id: int, current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    step = get_probe_chain_step_by_id(step_id)
    if step is None:
        raise HTTPException(status_code=404, detail="Step not found")
    chain = get_probe_chain_by_id(step[1])
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to delete this step")
    delete_probe_chain_step(step_id)
    log_audit(current_user["username"], "DELETE_PROBE_CHAIN_STEP", f"Chain Step Deleted: {step_id}")
    return {"message": "Chain Step removed Successfully"}

@app.put("/probe_chain_steps/{step_id}")
def modify_probe_chain_step(step_id: int, chain_id: int, step_number: int, endpoint_id: int, extract_json_path: Optional[str] = "", store_as: Optional[str] = "", current_user: dict = Depends(get_current_user)):
    check_write_permission(current_user)
    step = get_probe_chain_step_by_id(step_id)
    if step is None:
        raise HTTPException(status_code=404, detail="Step not found")
    chain = get_probe_chain_by_id(chain_id)
    if chain is None:
        raise HTTPException(status_code=404, detail="Chain not found")
    if current_user["company_id"] is not None and chain[1] != current_user["company_id"]:
        raise HTTPException(status_code=403, detail="Access denied to modify this step")
    if step_number < 1:
        raise HTTPException(status_code=400, detail="Step number must be at least 1")
    update_probe_chain_step(step_id, chain_id, step_number, endpoint_id, extract_json_path, store_as)
    log_audit(current_user["username"], "UPDATE_PROBE_CHAIN_STEP", f"Chain Step Updated: {step_number} (Chain_ID={chain_id})")
    return {"message": "Chain Step Updated Successfully"}



