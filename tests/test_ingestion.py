"""Tests for document ingestion."""

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from qdrant_client import QdrantClient

from app.config import Settings
from app.ingestion import cli
from app.ingestion.service import IngestionService
from app.retrieval.qdrant_store import QdrantStore


@pytest.fixture
def documents_dir(tmp_path: Path) -> Path:
    docs = tmp_path / "documents"
    docs.mkdir()
    (docs / "test.md").write_text("# Runbook\n\nShort content.")
    (docs / "empty.md").write_text("")
    return docs


@pytest.fixture
def mock_store() -> MagicMock:
    store = MagicMock()
    store.get_all_chunk_ids.return_value = set()
    return store


def test_ingest_processes_files(
    documents_dir: Path,
    mock_store: MagicMock,
) -> None:
    settings = Settings(DOCUMENTS_PATH=documents_dir)
    service = IngestionService(store=mock_store, settings=settings)
    files, created, skipped, errors = service.ingest_directory()
    assert files == 1
    assert created >= 1
    assert errors == []
    mock_store.upsert_chunks.assert_called_once()


def test_ingest_skips_existing_chunks(
    documents_dir: Path,
    mock_store: MagicMock,
) -> None:
    settings = Settings(DOCUMENTS_PATH=documents_dir)
    service = IngestionService(store=mock_store, settings=settings)

    mock_store.get_all_chunk_ids.return_value = set()
    _, created_first, _, _ = service.ingest_directory()
    assert created_first >= 1
    upserted_chunks = mock_store.upsert_chunks.call_args[0][0]
    existing_ids = {c.id for c in upserted_chunks}

    mock_store.get_all_chunk_ids.return_value = existing_ids
    mock_store.upsert_chunks.reset_mock()

    files, created, skipped, _ = service.ingest_directory()
    assert files == 1
    assert created == 0
    assert skipped >= 1
    mock_store.upsert_chunks.assert_not_called()


def test_ingest_force_reprocesses(
    documents_dir: Path,
    mock_store: MagicMock,
) -> None:
    settings = Settings(DOCUMENTS_PATH=documents_dir)
    mock_store.get_all_chunk_ids.return_value = {"some-id"}
    service = IngestionService(store=mock_store, settings=settings)
    _, created, _, _ = service.ingest_directory(force=True)
    assert created >= 1
    mock_store.upsert_chunks.assert_called_once()


def test_force_ingest_works_on_fresh_database(documents_dir: Path) -> None:
    """force=True deletes old chunks first, which must not fail with no collection."""
    settings = Settings(DOCUMENTS_PATH=documents_dir)
    embedding = MagicMock(dimension=3)
    embedding.embed_query.return_value = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    store = QdrantStore(
        settings=settings,
        embedding_service=embedding,
        client=QdrantClient(":memory:"),
    )
    service = IngestionService(store=store, settings=settings)

    _, created, _, errors = service.ingest_directory(force=True)
    assert created == 1
    assert errors == []

    service.ingest_directory(force=True)
    assert len(store.get_all_chunk_ids()) == 1


def test_ingest_command_fails_when_nothing_was_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "QdrantStore", MagicMock())
    service = MagicMock()
    monkeypatch.setattr(cli, "IngestionService", lambda _store: service)

    service.ingest_directory.return_value = (14, 72, 0, [])
    assert cli.main() == 0
    service.ingest_directory.return_value = (0, 0, 0, ["Documents directory not found"])
    assert cli.main() == 1
