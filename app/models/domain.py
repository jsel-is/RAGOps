"""Domain models for documents and retrieval."""

from datetime import datetime

from pydantic import BaseModel, Field


class DocumentMetadata(BaseModel):
    """Metadata describing a source document."""

    source: str
    document_type: str | None = None
    service: str | None = None
    environment: str | None = None
    component: str | None = None
    version: str | None = None
    status: str | None = None
    timestamp: datetime | None = None


class DocumentChunk(BaseModel):
    """A chunk of text derived from a source document."""

    id: str
    logical_id: str
    text: str
    chunk_number: int
    metadata: DocumentMetadata
    embedding_text: str | None = None

    @property
    def text_for_embedding(self) -> str:
        """Text actually sent to the embedding model (filename + heading prefixed)."""
        return self.embedding_text or self.text


class RetrievedChunk(BaseModel):
    """A document chunk returned by the retrieval layer with scoring."""

    chunk: DocumentChunk
    similarity_score: float = Field(ge=0.0, le=1.0)
    citation_label: str
