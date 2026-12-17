"""Tests for the structure-aware chunker."""

from pathlib import Path

import pytest

from app.config import Settings
from app.ingestion.chunker import (
    chunk_document,
    chunk_markdown,
    chunk_plain_text,
    chunk_yaml,
)
from app.ingestion.loader import make_chunk_id
from app.models.domain import DocumentMetadata


@pytest.fixture
def chunk_settings() -> Settings:
    return Settings(
        CHUNK_MAX_CHARS=200,
        CHUNK_OVERLAP_CHARS=50,
    )


@pytest.fixture
def metadata() -> DocumentMetadata:
    return DocumentMetadata(source="test.md", document_type="runbook")


def test_short_document_single_chunk(metadata: DocumentMetadata, chunk_settings: Settings) -> None:
    text = "Short document content that fits in one chunk."
    chunks = chunk_plain_text(text, metadata, chunk_settings)
    assert len(chunks) == 1
    assert chunks[0].chunk_number == 1
    assert chunks[0].text == text


def test_empty_file_returns_no_chunks(metadata: DocumentMetadata, chunk_settings: Settings) -> None:
    chunks = chunk_plain_text("", metadata, chunk_settings)
    assert chunks == []


def test_markdown_headings_preserved(metadata: DocumentMetadata, chunk_settings: Settings) -> None:
    text = "# Heading One\nContent under one.\n\n## Heading Two\nContent under two."
    chunks = chunk_markdown(text, metadata, chunk_settings)
    assert len(chunks) >= 2
    assert "# Heading One" in chunks[0].text
    assert "## Heading Two" in chunks[1].text


def test_oversized_section_split(metadata: DocumentMetadata, chunk_settings: Settings) -> None:
    long_text = "A" * 500
    chunks = chunk_plain_text(long_text, metadata, chunk_settings)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk.text) <= chunk_settings.chunk_max_chars


def test_chunk_ids_are_deterministic(metadata: DocumentMetadata) -> None:
    text = "Deterministic content"
    id1 = make_chunk_id(metadata.source, 1, text)
    id2 = make_chunk_id(metadata.source, 1, text)
    id3 = make_chunk_id(metadata.source, 2, text)
    assert id1 == id2
    assert id1 != id3


def test_yaml_multiple_resources(chunk_settings: Settings) -> None:
    yaml_text = """
apiVersion: v1
kind: ConfigMap
metadata:
  name: test-cm
data:
  key: value
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: inference-worker
spec:
  replicas: 2
"""
    metadata = DocumentMetadata(source="manifest.yaml", document_type="manifest")
    chunks = chunk_yaml(yaml_text, metadata, chunk_settings)
    assert len(chunks) >= 2
    assert "ConfigMap" in chunks[0].text or "Deployment" in chunks[0].text


def test_chunk_document_from_path(tmp_path: Path, chunk_settings: Settings) -> None:
    doc_path = tmp_path / "sample.md"
    doc_path.write_text("# Title\n\nParagraph one.\n\nParagraph two.")
    chunks = chunk_document(doc_path, tmp_path, doc_path.read_text(), chunk_settings)
    assert len(chunks) >= 1
    assert chunks[0].metadata.source == "sample.md"


def test_chunk_logical_ids(metadata: DocumentMetadata, chunk_settings: Settings) -> None:
    text = "## Remediation Applied\n\nFixed the issue."
    chunks = chunk_markdown(text, metadata, chunk_settings)
    assert chunks[0].logical_id == "test.md#remediation-applied"


def test_repeated_ingestion_same_ids(metadata: DocumentMetadata, chunk_settings: Settings) -> None:
    text = "Same content ingested twice."
    chunks1 = chunk_plain_text(text, metadata, chunk_settings)
    chunks2 = chunk_plain_text(text, metadata, chunk_settings)
    assert [c.id for c in chunks1] == [c.id for c in chunks2]


def test_bare_heading_becomes_context_not_a_chunk(
    metadata: DocumentMetadata, chunk_settings: Settings
) -> None:
    text = "# Runbook\n\n## Oscillation\n\n### Symptoms\n\nReplicas flap.\n\n## Limits\n\nMax: 20."
    chunks = chunk_markdown(text, metadata, chunk_settings)
    assert [c.logical_id for c in chunks] == ["test.md#symptoms", "test.md#limits"]
    assert chunks[0].text == "# Runbook\n## Oscillation\n\n### Symptoms\n\nReplicas flap."
    assert chunks[1].text == "# Runbook\n\n## Limits\n\nMax: 20."


def test_comment_in_code_fence_is_not_a_heading(
    metadata: DocumentMetadata, chunk_settings: Settings
) -> None:
    text = "## Rules\n\n```yaml\n# a comment\nexpr: up\n```\n\nAfter.\n\n## Next\n\nBody."
    chunks = chunk_markdown(text, metadata, chunk_settings)
    assert [c.logical_id for c in chunks] == ["test.md#rules", "test.md#next"]
    assert "# a comment\nexpr: up\n```\n\nAfter." in chunks[0].text


def test_split_parts_keep_context_within_max_chars(
    metadata: DocumentMetadata, chunk_settings: Settings
) -> None:
    text = "# Service A\n\n## Details\n\n" + "word " * 100
    chunks = chunk_markdown(text, metadata, chunk_settings)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.text.startswith("# Service A\n\n")
        assert len(chunk.text) <= chunk_settings.chunk_max_chars
