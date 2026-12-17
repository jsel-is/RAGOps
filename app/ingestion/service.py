"""Document ingestion orchestration."""

from app.config import Settings, get_settings
from app.ingestion.chunker import chunk_document
from app.ingestion.loader import DocumentLoadError, discover_documents, load_document_text
from app.logging_config import get_logger
from app.models.domain import DocumentChunk
from app.retrieval.qdrant_store import QdrantStore

logger = get_logger(__name__)


class IngestionService:
    """Loads, chunks, embeds, and stores documents."""

    def __init__(
        self,
        store: QdrantStore,
        settings: Settings | None = None,
    ) -> None:
        self._store = store
        self._settings = settings or get_settings()

    def ingest_directory(
        self,
        subdirectory: str | None = None,
        force: bool = False,
    ) -> tuple[int, int, int, list[str]]:
        base_path = self._settings.documents_path.resolve()
        if subdirectory:
            candidate = (base_path / subdirectory).resolve()
            if not str(candidate).startswith(str(base_path)):
                raise DocumentLoadError(f"Path traversal rejected: {subdirectory}")
            ingest_path = candidate
        else:
            ingest_path = base_path

        errors: list[str] = []
        files_processed = 0
        chunks_created = 0
        chunks_skipped = 0

        try:
            documents = discover_documents(ingest_path, self._settings)
        except DocumentLoadError as exc:
            errors.append(str(exc))
            return 0, 0, 0, errors

        existing_ids: set[str] = set()
        if not force:
            existing_ids = self._store.get_all_chunk_ids()

        all_chunks: list[DocumentChunk] = []
        sources_seen: set[str] = set()

        for doc_path in documents:
            try:
                text = load_document_text(doc_path, base_path, self._settings)
                chunks = chunk_document(doc_path, base_path, text, self._settings)

                if not chunks:
                    logger.info("Empty document skipped: %s", doc_path)
                    continue

                files_processed += 1
                sources_seen.add(chunks[0].metadata.source)
                for chunk in chunks:
                    if chunk.id in existing_ids and not force:
                        chunks_skipped += 1
                    else:
                        all_chunks.append(chunk)

            except DocumentLoadError as exc:
                msg = f"{doc_path}: {exc}"
                logger.warning(msg)
                errors.append(msg)
            except Exception as exc:
                msg = f"{doc_path}: unexpected error: {exc}"
                logger.exception(msg)
                errors.append(msg)

        # Remove legacy bare-UUID chunks left over from older ingest schemes.
        self._store.delete_stale_chunks()

        # On force, drop each document's existing chunks before re-ingesting so
        # superseded sections do not linger alongside the refreshed ones.
        if force:
            # On a fresh database there is no collection to delete from yet.
            self._store.ensure_collection()
            for source in sources_seen:
                self._store.delete_by_source(source)

        if all_chunks:
            self._store.upsert_chunks(all_chunks)
            chunks_created = len(all_chunks)

        return files_processed, chunks_created, chunks_skipped, errors
