"""FastAPI route handlers."""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.responses import Response

from app import __version__
from app.config import Settings, get_settings
from app.generation.ollama_client import OllamaError
from app.generation.service import GenerationService
from app.ingestion.service import IngestionService
from app.logging_config import get_logger
from app.models.api import (
    AskRequest,
    AskResponse,
    HealthResponse,
    IngestRequest,
    IngestResponse,
    SearchRequest,
    SearchResponse,
    SearchResultItem,
    SourceReference,
)
from app.observability.metrics import (
    EMPTY_RETRIEVAL_COUNT,
    GENERATION_DURATION,
    INGESTION_DURATION,
    OLLAMA_FAILURE_COUNT,
    QDRANT_FAILURE_COUNT,
    RETRIEVED_CHUNK_COUNT,
)
from app.retrieval.qdrant_store import QdrantStore
from app.retrieval.retriever import Retriever

logger = get_logger(__name__)

router = APIRouter()


def _get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def get_qdrant_store(settings: Annotated[Settings, Depends(get_settings)]) -> QdrantStore:
    return QdrantStore(settings=settings)


def get_retriever(
    store: Annotated[QdrantStore, Depends(get_qdrant_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Retriever:
    return Retriever(store=store, settings=settings)


def get_ingestion_service(
    store: Annotated[QdrantStore, Depends(get_qdrant_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IngestionService:
    return IngestionService(store=store, settings=settings)


def get_generation_service() -> GenerationService:
    return GenerationService()


@router.get("/health", response_model=HealthResponse)
async def health(
    store: Annotated[QdrantStore, Depends(get_qdrant_store)],
) -> HealthResponse:
    qdrant_status = "ok" if store.is_healthy() else "unavailable"
    overall = "ok" if qdrant_status == "ok" else "degraded"
    return HealthResponse(status=overall, qdrant=qdrant_status, version=__version__)


@router.get("/metrics")
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.post("/ingest", response_model=IngestResponse)
async def ingest(
    request: Request,
    body: IngestRequest,
    service: Annotated[IngestionService, Depends(get_ingestion_service)],
) -> IngestResponse:
    request_id = _get_request_id(request)
    start = time.perf_counter()
    try:
        files_processed, chunks_created, chunks_skipped, errors = service.ingest_directory(
            subdirectory=body.path,
            force=body.force,
        )
        INGESTION_DURATION.observe(time.perf_counter() - start)
        logger.info(
            "Ingestion complete: files=%d created=%d skipped=%d errors=%d",
            files_processed,
            chunks_created,
            chunks_skipped,
            len(errors),
            extra={"request_id": request_id},
        )
        return IngestResponse(
            files_processed=files_processed,
            chunks_created=chunks_created,
            chunks_skipped=chunks_skipped,
            errors=errors,
        )
    except Exception as exc:
        QDRANT_FAILURE_COUNT.inc()
        logger.exception("Ingestion failed", extra={"request_id": request_id})
        raise HTTPException(status_code=500, detail="Ingestion failed") from exc


@router.post("/search", response_model=SearchResponse)
async def search(
    request: Request,
    body: SearchRequest,
    retriever: Annotated[Retriever, Depends(get_retriever)],
) -> SearchResponse:
    request_id = _get_request_id(request)
    try:
        results = retriever.retrieve(
            query=body.query,
            top_k=body.top_k,
            minimum_score=body.minimum_score,
            filters=body.filters,
        )
        if not results:
            EMPTY_RETRIEVAL_COUNT.labels(endpoint="/search").inc()

        RETRIEVED_CHUNK_COUNT.observe(len(results))

        items = [
            SearchResultItem(
                label=r.citation_label,
                source=r.chunk.metadata.source,
                chunk_number=r.chunk.chunk_number,
                score=r.similarity_score,
                text=r.chunk.text,
                metadata=r.chunk.metadata,
            )
            for r in results
        ]
        return SearchResponse(
            query=body.query,
            results=items,
            retrieval_count=len(items),
        )
    except Exception as exc:
        QDRANT_FAILURE_COUNT.inc()
        logger.exception("Search failed", extra={"request_id": request_id})
        raise HTTPException(status_code=500, detail="Search failed") from exc


@router.post("/ask", response_model=AskResponse)
async def ask(
    request: Request,
    body: AskRequest,
    retriever: Annotated[Retriever, Depends(get_retriever)],
    generation: Annotated[GenerationService, Depends(get_generation_service)],
) -> AskResponse:
    request_id = _get_request_id(request)
    try:
        results = retriever.retrieve(
            query=body.question,
            top_k=body.top_k,
            minimum_score=body.minimum_score,
            filters=body.filters,
        )
        if not results:
            EMPTY_RETRIEVAL_COUNT.labels(endpoint="/ask").inc()

        RETRIEVED_CHUNK_COUNT.observe(len(results))

        gen_start = time.perf_counter()
        answer, insufficient = await generation.generate_answer(body.question, results)
        GENERATION_DURATION.observe(time.perf_counter() - gen_start)

        sources = [
            SourceReference(
                label=r.citation_label,
                source=r.chunk.metadata.source,
                chunk_number=r.chunk.chunk_number,
                score=r.similarity_score,
                metadata=r.chunk.metadata,
            )
            for r in results
        ]

        return AskResponse(
            answer=answer,
            sources=sources,
            retrieval_count=len(results),
            insufficient_evidence=insufficient,
        )
    except OllamaError as exc:
        OLLAMA_FAILURE_COUNT.inc()
        logger.error("Ollama error: %s", exc, extra={"request_id": request_id})
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        QDRANT_FAILURE_COUNT.inc()
        logger.exception("Ask failed", extra={"request_id": request_id})
        raise HTTPException(status_code=500, detail="Ask request failed") from exc
