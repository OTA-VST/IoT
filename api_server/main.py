"""
FastAPI application entry point.
"""
import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from config import API_HOST, API_PORT, CORS_ORIGINS
from database import AsyncSessionLocal, Base, engine
from retrain_monitor import run_monitor
from routers import alerts, inspections, stats
from routers import retrain
from websocket_manager import manager as ws_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: run startup logic, yield, then shutdown."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables verified / created.")

    monitor_task = asyncio.create_task(run_monitor(AsyncSessionLocal))

    yield

    monitor_task.cancel()
    try:
        await monitor_task
    except asyncio.CancelledError:
        pass
    await engine.dispose()
    logger.info("Database engine disposed.")


app = FastAPI(
    title="IoT Inspection API",
    description="AI visual inspection results, alerts, and line statistics",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(alerts.router)
app.include_router(inspections.router)
app.include_router(stats.router)
app.include_router(retrain.router)

# Expose /metrics endpoint for Prometheus scraping
Instrumentator().instrument(app).expose(app, include_in_schema=False)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Real-time push endpoint. Server sends inspection events; client just keeps connection open."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # keepalive ping every 30 s so proxies don't close idle connections
            await asyncio.sleep(30)
            await websocket.send_text('{"type":"ping"}')
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)


if __name__ == "__main__":
    uvicorn.run("main:app", host=API_HOST, port=API_PORT, reload=False)
