import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from prometheus_client import start_http_server
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.deps import get_indexing_service
from app.api.routes import router
from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.messaging.consumer import NoteEventConsumer, dead_letter_depth
from app.services.periodic_reconciler import PeriodicReconciler

configure_logging(get_settings().log_format)
logger = logging.getLogger(__name__)

# Same histogram buckets as the Knowledge service's http.server.requests SLOs.
LATENCY_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    # Separate port: nginx proxies /rag-api/ to the app port, so /metrics there would be public.
    metrics_server = start_http_server(settings.metrics_port)[0] if settings.metrics_port else None
    consumer: NoteEventConsumer | None = None
    reconciler: PeriodicReconciler | None = None
    if settings.rabbitmq_enabled:
        indexing_service = get_indexing_service()
        consumer = NoteEventConsumer(settings, indexing_service.sync_note, indexing_service.rebuild_index)
        consumer.start()
    if settings.reconcile_interval_seconds > 0:
        reconciler = PeriodicReconciler(
            get_indexing_service().reconcile_index,
            interval_seconds=settings.reconcile_interval_seconds,
            initial_delay_seconds=settings.reconcile_initial_delay_seconds,
            dead_letter_depth=(lambda: dead_letter_depth(settings)) if settings.rabbitmq_enabled else None,
        )
        reconciler.start()
    yield
    if reconciler is not None:
        reconciler.stop()
    if consumer is not None:
        consumer.stop()
    if metrics_server is not None:
        metrics_server.shutdown()


app = FastAPI(
    title="Mnemo RAG Service",
    version="0.1.0",
    description="RAG service for indexing Knowledge service notes and answering questions with references.",
    lifespan=lifespan,
)
app.include_router(router)
if get_settings().metrics_port:
    Instrumentator(excluded_handlers=["^/api/v1/health$"]).instrument(app, latency_lowr_buckets=LATENCY_BUCKETS)


@app.exception_handler(httpx.HTTPError)
def upstream_error_handler(_: Request, exc: httpx.HTTPError) -> JSONResponse:
    logger.error("Upstream call failed (%s)", type(exc).__name__)
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
        return JSONResponse(
            status_code=503,
            content={"detail": "AI provider quota exceeded. Please try again later."},
        )
    return JSONResponse(status_code=502, content={"detail": "An upstream dependency (notes or AI provider) failed or is unavailable."})


@app.exception_handler(Exception)
def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})
