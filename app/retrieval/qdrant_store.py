"""Qdrant vector store repository."""

from datetime import datetime
from typing import Any, cast

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.config import Settings, get_settings
from app.embeddings.service import EmbeddingService, get_embedding_service
from app.logging_config import get_logger
from app.models.domain import DocumentChunk, DocumentMetadata

logger = get_logger(__name__)


class QdrantDimensionError(Exception):
    """Raised when collection vector dimension does not match the embedding model."""


class QdrantStore:
    """Repository for document chunk vectors in Qdrant."""

    def __init__(
        self,
        settings: Settings | None = None,
        embedding_service: EmbeddingService | None = None,
        client: QdrantClient | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._embedding_service = embedding_service or get_embedding_service()
        self._client = client or QdrantClient(
            url=self._settings.qdrant_url,
            timeout=int(self._settings.http_timeout_seconds),
            check_compatibility=False,
        )

    @property
    def client(self) -> QdrantClient:
        return self._client

    def ensure_collection(self) -> None:
        """Create the collection if missing and validate vector dimension."""
        dimension = self._embedding_service.dimension
        collection_name = self._settings.qdrant_collection

        collections = self._client.get_collections().collections
        exists = any(c.name == collection_name for c in collections)

        if not exists:
            logger.info("Creating Qdrant collection %s (dim=%d)", collection_name, dimension)
            self._client.create_collection(
                collection_name=collection_name,
                vectors_config=qmodels.VectorParams(
                    size=dimension,
                    distance=qmodels.Distance.COSINE,
                ),
            )
            return

        info = self._client.get_collection(collection_name)
        existing_size = info.config.params.vectors.size  # type: ignore[union-attr]
        if existing_size != dimension:
            raise QdrantDimensionError(
                f"Collection '{collection_name}' dimension {existing_size} "
                f"does not match embedding model dimension {dimension}"
            )

    def _metadata_to_payload(self, metadata: DocumentMetadata) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "source": metadata.source,
            "document_type": metadata.document_type,
            "service": metadata.service,
            "environment": metadata.environment,
            "component": metadata.component,
            "version": metadata.version,
            "status": metadata.status,
        }
        if metadata.timestamp is not None:
            payload["timestamp"] = metadata.timestamp.isoformat()
        return payload

    def _payload_to_metadata(self, payload: dict[str, Any]) -> DocumentMetadata:
        timestamp_raw = payload.get("timestamp")
        timestamp: datetime | None = None
        if isinstance(timestamp_raw, str):
            timestamp = datetime.fromisoformat(timestamp_raw)

        return DocumentMetadata(
            source=str(payload.get("source", "")),
            document_type=payload.get("document_type"),
            service=payload.get("service"),
            environment=payload.get("environment"),
            component=payload.get("component"),
            version=payload.get("version"),
            status=payload.get("status"),
            timestamp=timestamp,
        )

    def _chunk_to_point(self, chunk: DocumentChunk) -> qmodels.PointStruct:
        vector = self._embedding_service.embed_query(chunk.text_for_embedding)
        payload = self._metadata_to_payload(chunk.metadata)
        payload.update(
            {
                "chunk_id": chunk.id,
                "logical_id": chunk.logical_id,
                "text": chunk.text,
                "chunk_number": chunk.chunk_number,
            }
        )
        return qmodels.PointStruct(
            id=chunk.id,
            vector=vector.tolist(),
            payload=payload,
        )

    def upsert_chunks(self, chunks: list[DocumentChunk]) -> None:
        """Embed and upsert document chunks."""
        if not chunks:
            return
        self.ensure_collection()
        points = [self._chunk_to_point(chunk) for chunk in chunks]
        self._client.upsert(
            collection_name=self._settings.qdrant_collection,
            points=points,
        )
        logger.info("Upserted %d chunks to Qdrant", len(points))

    def delete_by_source(self, source: str) -> None:
        """Delete all chunks belonging to a source document."""
        self._client.delete(
            collection_name=self._settings.qdrant_collection,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="source",
                            match=qmodels.MatchValue(value=source),
                        )
                    ]
                )
            ),
        )

    def delete_stale_chunks(self) -> int:
        """Delete legacy chunks whose logical_id is a bare UUID (no '#section')."""
        try:
            collections = self._client.get_collections().collections
            if not any(c.name == self._settings.qdrant_collection for c in collections):
                return 0
        except Exception:
            return 0

        stale_ids: list[str] = []
        offset: Any = None
        while True:
            records, next_offset = self._client.scroll(
                collection_name=self._settings.qdrant_collection,
                limit=256,
                offset=cast(Any, offset),
                with_payload=["logical_id"],
                with_vectors=False,
            )
            for record in records:
                logical_id = ""
                if record.payload:
                    logical_id = str(record.payload.get("logical_id", ""))
                if "#" not in logical_id:
                    stale_ids.append(str(record.id))
            if next_offset is None:
                break
            offset = next_offset

        if stale_ids:
            self._client.delete(
                collection_name=self._settings.qdrant_collection,
                points_selector=qmodels.PointIdsList(points=cast(Any, stale_ids)),
            )
            logger.info("Deleted %d stale chunks from Qdrant", len(stale_ids))
        return len(stale_ids)

    def get_all_chunk_ids(self) -> set[str]:
        """Return all chunk IDs currently stored."""
        try:
            collections = self._client.get_collections().collections
            exists = any(c.name == self._settings.qdrant_collection for c in collections)
            if not exists:
                return set()
        except Exception:
            return set()

        ids: set[str] = set()
        offset: Any = None

        while True:
            records, next_offset = self._client.scroll(
                collection_name=self._settings.qdrant_collection,
                limit=256,
                offset=cast(Any, offset),
                with_payload=["chunk_id"],
                with_vectors=False,
            )
            for record in records:
                if record.payload and "chunk_id" in record.payload:
                    ids.add(str(record.payload["chunk_id"]))
                elif record.id is not None:
                    ids.add(str(record.id))

            if next_offset is None:
                break
            offset = next_offset

        return ids

    def query_vectors(
        self,
        vector: list[float],
        top_k: int,
        filters: qmodels.Filter | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        self.ensure_collection()
        response = self._client.query_points(
            collection_name=self._settings.qdrant_collection,
            query=vector,
            limit=top_k,
            query_filter=filters,
            with_payload=True,
        )

        output: list[tuple[DocumentChunk, float]] = []
        for hit in response.points:
            if hit.payload is None:
                continue
            payload = dict(hit.payload)
            metadata = self._payload_to_metadata(payload)
            chunk = DocumentChunk(
                id=str(payload.get("chunk_id", hit.id)),
                logical_id=str(payload.get("logical_id", payload.get("chunk_id", hit.id))),
                text=str(payload.get("text", "")),
                chunk_number=int(payload.get("chunk_number", 0)),
                metadata=metadata,
            )
            score = float(hit.score)
            output.append((chunk, score))

        return output

    def is_healthy(self) -> bool:
        """Check Qdrant connectivity."""
        try:
            self._client.get_collections()
            return True
        except Exception:
            return False
