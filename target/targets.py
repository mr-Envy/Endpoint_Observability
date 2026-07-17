from fastapi import FastAPI, Response, Request, Form
import asyncio
import random

app = FastAPI()

@app.api_route("/health", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def health(request: Request):
    return Response(content='{"status":"ok"}', media_type="application/json")

@app.api_route("/small", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def small(request: Request):
    return Response(content='{"message":"small payload"}', media_type="application/json")

@app.api_route("/medium", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def medium(request: Request):
    return Response(content='{"data":"' + 'x' * 10000 + '"}', media_type="application/json")

@app.api_route("/large", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def large(request: Request):
    return Response(content='{"data":"' + 'x' * 100000 + '"}', media_type="application/json")

@app.api_route("/slow", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def slow(request: Request):
    await asyncio.sleep(random.uniform(0.5, 2.0))
    return Response(content='{"status":"slow"}', media_type="application/json")

@app.post("/oauth2/token")
async def oauth2_token(
    grant_type: str = Form(...),
    refresh_token: str = Form(...),
    client_id: str = Form(...),
    client_secret: str = Form(...)
):
    if grant_type == "refresh_token":
        return {
            "access_token": "mock-access-token-98765",
            "token_type": "bearer",
            "expires_in": 3600,
            "refresh_token": "mock-refresh-token-98765"
        }
    return Response(content='{"error":"unsupported_grant_type"}', status_code=400, media_type="application/json")

@app.api_route("/secure", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def secure(request: Request):
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return Response(
            content='{"status":"unauthorized", "error":"Missing Authorization header"}',
            status_code=401,
            media_type="application/json"
        )
    return Response(content=f'{{"status":"authorized", "auth":"{auth_header}"}}', media_type="application/json")