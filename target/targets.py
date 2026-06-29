from fastapi import FastAPI, Response
import asyncio
import random

app = FastAPI()

@app.get("/health")
async def health():
    return Response(content='{"status":"ok"}', media_type="application/json")

@app.get("/small")
async def small():
    return Response(content='{"message":"small payload"}', media_type="application/json")

@app.get("/medium")
async def medium():
    return Response(content='{"data":"' + 'x' * 10000 + '"}', media_type="application/json")

@app.get("/large")
async def large():
    return Response(content='{"data":"' + 'x' * 100000 + '"}', media_type="application/json")


@app.get("/slow")
async def slow():
    await asyncio.sleep(random.uniform(0.5, 2.0))
    return Response(content='{"status":"slow"}', media_type="application/json")