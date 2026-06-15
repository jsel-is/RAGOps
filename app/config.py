"""Application configuration via environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the RAGOps application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Qdrant
    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    qdrant_collection: str = Field(default="ragops_documents", alias="QDRANT_COLLECTION")

    # Ollama
    ollama_url: str = Field(default="http://localhost:11434", alias="OLLAMA_URL")
    ollama_model: str = Field(default="qwen3:4b", alias="OLLAMA_MODEL")
    ollama_timeout_seconds: float = Field(default=120.0, alias="OLLAMA_TIMEOUT_SECONDS")

    # Embeddings
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        alias="EMBEDDING_MODEL",
    )

    # Documents
    documents_path: Path = Field(default=Path("documents"), alias="DOCUMENTS_PATH")
    max_document_size_bytes: int = Field(default=5_000_000, alias="MAX_DOCUMENT_SIZE_BYTES")
    allowed_extensions: frozenset[str] = frozenset({".txt", ".md", ".yaml", ".yml"})

    # Retrieval
    retrieval_top_k: int = Field(default=5, alias="RETRIEVAL_TOP_K")
    retrieval_candidate_k: int = Field(default=20, alias="RETRIEVAL_CANDIDATE_K")
    max_chunks_per_source: int = Field(default=2, alias="MAX_CHUNKS_PER_SOURCE")
    near_duplicate_similarity_threshold: float = Field(
        default=0.95,
        alias="NEAR_DUPLICATE_SIMILARITY_THRESHOLD",
    )
    minimum_similarity_score: float = Field(default=0.3, alias="MINIMUM_SIMILARITY_SCORE")
    chunk_max_chars: int = Field(default=1500, alias="CHUNK_MAX_CHARS")
    chunk_overlap_chars: int = Field(default=200, alias="CHUNK_OVERLAP_CHARS")

    # Evaluation thresholds
    eval_hit_rate_at_5_threshold: float = Field(default=0.70, alias="HIT_RATE_AT_5_THRESHOLD")
    eval_hit_rate_at_1_threshold: float = Field(default=0.10, alias="HIT_RATE_AT_1_THRESHOLD")
    eval_recall_at_5_threshold: float = Field(default=0.70, alias="RECALL_AT_5_THRESHOLD")
    eval_mrr_threshold: float = Field(default=0.50, alias="MRR_THRESHOLD")
    eval_answerable_chunk_hit_at_5_threshold: float = Field(
        default=0.70, alias="ANSWERABLE_CHUNK_HIT_AT_5_THRESHOLD"
    )
    eval_max_stale_chunk_failures: float = Field(
        default=0.0, alias="MAX_STALE_CHUNK_FAILURES"
    )

    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # HTTP
    http_timeout_seconds: float = Field(default=30.0, alias="HTTP_TIMEOUT_SECONDS")

    @field_validator("documents_path", mode="before")
    @classmethod
    def _coerce_documents_path(cls, value: str | Path) -> Path:
        return Path(value)

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.upper()


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
