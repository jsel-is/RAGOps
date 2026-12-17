"""Ingest documents without the API: ``python -m app.ingestion.cli``."""

import sys

from app.ingestion.service import IngestionService
from app.retrieval.qdrant_store import QdrantStore


def main() -> int:
    files, created, _, errors = IngestionService(QdrantStore()).ingest_directory(force=True)
    print(f"Ingested {files} files into {created} chunks")
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors or not created else 0


if __name__ == "__main__":
    sys.exit(main())
