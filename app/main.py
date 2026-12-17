"""FastAPI application entry point."""

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app import __version__
from app.api.routes import router
from app.config import get_settings
from app.logging_config import setup_logging
from app.observability.metrics import REQUEST_COUNT, REQUEST_LATENCY


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach a unique request ID to each request for structured logging."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        # Use the route, not the URL: every unknown URL would otherwise add a new time series.
        endpoint = getattr(request.scope.get("route"), "path", "unmatched")
        REQUEST_LATENCY.labels(method=request.method, endpoint=endpoint).observe(duration)
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=endpoint,
            status=str(response.status_code),
        ).inc()
        response.headers["X-Request-ID"] = request_id
        return response


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Application startup and shutdown hooks."""
    setup_logging()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title="RAGOps",
        description="RAG pipeline for Kubernetes and MLOps incident diagnosis",
        version=__version__,
        lifespan=lifespan,
    )
    application.add_middleware(RequestIdMiddleware)
    application.include_router(router)
    application.state.settings = settings
    return application


app = create_app()
