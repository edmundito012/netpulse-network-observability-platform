"""NetPulse FastAPI application entrypoint."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import generate_latest

from app.api.health import router as health_router
from app.api.router import router as application_router
from app.api.v1.router import router as api_v1_router
from app.core.logging import logger
from app.middleware.request_logging import RequestLoggingMiddleware
from app.services.api_state_service import (
    api_state_loop,
    refresh_api_state,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start and stop application-owned resources."""

    logger.info("Starting NetPulse application")

    await asyncio.to_thread(refresh_api_state)
    stop = asyncio.Event()
    state_task = asyncio.create_task(api_state_loop(stop))
    app.state.startup_complete = True

    try:
        yield
    finally:
        app.state.startup_complete = False

        logger.info("Stopping NetPulse application")

        stop.set()
        await state_task


app = FastAPI(
    title="NetPulse API",
    description="Network Observability Platform API",
    version="0.5.0",
    lifespan=lifespan,
)

app.state.startup_complete = False

app.add_middleware(RequestLoggingMiddleware)
app.include_router(health_router)
app.include_router(application_router)
app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/")
def root() -> dict[str, str]:
    """Return basic application metadata."""

    return {
        "app": "NetPulse",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/metrics")
def metrics() -> Response:
    """Expose NetPulse Prometheus metrics."""

    return Response(
        generate_latest(),
        media_type="text/plain",
    )
