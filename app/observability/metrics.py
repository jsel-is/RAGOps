"""Prometheus metrics for RAGOps."""

from prometheus_client import Counter, Histogram

REQUEST_COUNT = Counter(
    "ragops_request_count",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

REQUEST_LATENCY = Histogram(
    "ragops_request_latency_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)

INGESTION_DURATION = Histogram(
    "ragops_ingestion_duration_seconds",
    "Document ingestion duration",
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)

EMBEDDING_DURATION = Histogram(
    "ragops_embedding_duration_seconds",
    "Embedding computation duration",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

VECTOR_QUERY_DURATION = Histogram(
    "ragops_vector_query_duration_seconds",
    "Qdrant vector query duration",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)

GENERATION_DURATION = Histogram(
    "ragops_generation_duration_seconds",
    "Ollama generation duration",
    buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)

EMPTY_RETRIEVAL_COUNT = Counter(
    "ragops_empty_retrieval_count",
    "Queries that returned zero chunks",
    ["endpoint"],
)

RETRIEVED_CHUNK_COUNT = Histogram(
    "ragops_retrieved_chunk_count",
    "Number of chunks retrieved per query",
    buckets=(0, 1, 2, 3, 5, 8, 10, 15, 20),
)

OLLAMA_FAILURE_COUNT = Counter(
    "ragops_ollama_failure_count",
    "Ollama generation failures",
)

QDRANT_FAILURE_COUNT = Counter(
    "ragops_qdrant_failure_count",
    "Qdrant operation failures",
)
