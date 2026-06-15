"""API request and response models."""

from pydantic import BaseModel, Field

from app.models.domain import DocumentMetadata


class IngestRequest(BaseModel):
    """Optional parameters for document ingestion."""

    path: str | None = Field(
        default=None,
        description="Optional subdirectory within DOCUMENTS_PATH to ingest",
    )
    force: bool = Field(
        default=False,
        description="Re-ingest documents even if chunks already exist",
    )


class IngestResponse(BaseModel):
    """Result of a document ingestion run."""

    files_processed: int
    chunks_created: int
    chunks_skipped: int
    errors: list[str]


class SearchFilters(BaseModel):
    """Optional metadata filters for retrieval."""

    service: str | None = None
    environment: str | None = None
    component: str | None = None
    document_type: str | None = None
    source: str | None = None


class SearchRequest(BaseModel):
    """Request for raw retrieval without generation."""

    query: str = Field(min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=50)
    minimum_score: float | None = Field(default=None, ge=0.0, le=1.0)
    filters: SearchFilters | None = None


class SourceReference(BaseModel):
    """A cited source returned with generated answers."""

    label: str
    source: str
    chunk_number: int
    score: float
    metadata: DocumentMetadata


class SearchResultItem(BaseModel):
    """A single retrieval result."""

    label: str
    source: str
    chunk_number: int
    score: float
    text: str
    metadata: DocumentMetadata


class SearchResponse(BaseModel):
    """Raw retrieval results."""

    query: str
    results: list[SearchResultItem]
    retrieval_count: int


class AskRequest(BaseModel):
    """Request for retrieval-augmented generation."""

    question: str = Field(min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=50)
    minimum_score: float | None = Field(default=None, ge=0.0, le=1.0)
    filters: SearchFilters | None = None


class AskResponse(BaseModel):
    """Generated answer with source citations."""

    answer: str
    sources: list[SourceReference]
    retrieval_count: int
    insufficient_evidence: bool


class HealthResponse(BaseModel):
    """Application health status."""

    status: str
    qdrant: str
    version: str
