"""Tests for API endpoints."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_generation_service
from app.generation.service import GenerationService
from app.main import create_app
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk
from app.retrieval.qdrant_store import QdrantStore
from app.retrieval.retriever import Retriever


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    return TestClient(app)


def _mock_retrieved() -> list[RetrievedChunk]:
    chunk = DocumentChunk(
        id="test-id",
        logical_id="scaling-postmortem.md#root-cause",
        text="Oscillation caused by unstable metrics.",
        chunk_number=1,
        metadata=DocumentMetadata(
            source="scaling-postmortem.md",
            document_type="postmortem",
            service="inference-worker",
        ),
    )
    return [RetrievedChunk(chunk=chunk, similarity_score=0.85, citation_label="S1")]


def test_health_endpoint(client: TestClient) -> None:
    with patch.object(QdrantStore, "is_healthy", return_value=True):
        response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("ok", "degraded")
    assert "qdrant" in data
    assert "version" in data


def test_metrics_endpoint(client: TestClient) -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "ragops_request_count" in response.text


def test_unknown_urls_share_one_metric_label(client: TestClient) -> None:
    client.get("/no-such-page-1")
    client.get("/health")
    metrics = client.get("/metrics").text
    assert 'endpoint="unmatched"' in metrics
    assert 'endpoint="/health"' in metrics
    assert "no-such-page" not in metrics


def test_search_endpoint(client: TestClient) -> None:
    with patch.object(Retriever, "retrieve", return_value=_mock_retrieved()):
        response = client.post("/search", json={"query": "why oscillation?"})
    assert response.status_code == 200
    data = response.json()
    assert data["retrieval_count"] == 1
    assert data["results"][0]["label"] == "S1"
    assert data["results"][0]["source"] == "scaling-postmortem.md"


def test_ask_endpoint(client: TestClient) -> None:
    mock_generation = MagicMock(spec=GenerationService)
    mock_generation.generate_answer = AsyncMock(
        return_value=(
            "Summary\nReplica oscillation due to unstable metrics [S1].\n\n"
            "Evidence\n[S1] describes unstable queue-depth metric.\n\n"
            "Likely causes\nMetric noise.\n\n"
            "Recommended next checks\nReview metrics.\n\n"
            "Uncertainty\nLow.",
            False,
        )
    )

    app = create_app()
    app.dependency_overrides[get_generation_service] = lambda: mock_generation

    with (
        patch.object(Retriever, "retrieve", return_value=_mock_retrieved()),
        TestClient(app) as ask_client,
    ):
        response = ask_client.post("/ask", json={"question": "Why did replicas oscillate?"})

    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert len(data["sources"]) == 1
    assert data["sources"][0]["label"] == "S1"
    assert data["insufficient_evidence"] is False


def test_ask_no_results(client: TestClient) -> None:
    mock_generation = MagicMock(spec=GenerationService)
    mock_generation.generate_answer = AsyncMock(
        return_value=("Summary\nInsufficient evidence.\n\nEvidence\nNone.\n\n", True)
    )

    app = create_app()
    app.dependency_overrides[get_generation_service] = lambda: mock_generation

    with patch.object(Retriever, "retrieve", return_value=[]), TestClient(app) as ask_client:
        response = ask_client.post("/ask", json={"question": "Unknown topic?"})

    assert response.status_code == 200
    data = response.json()
    assert data["retrieval_count"] == 0
