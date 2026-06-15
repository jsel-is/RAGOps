"""Document loading with security validation."""

import hashlib
import uuid
from pathlib import Path

from app.config import Settings, get_settings
from app.logging_config import get_logger
from app.models.domain import DocumentMetadata

logger = get_logger(__name__)


class DocumentLoadError(Exception):
    """Raised when a document cannot be loaded safely."""


def _infer_document_type(path: Path) -> str | None:
    suffix = path.suffix.lower()
    mapping = {
        ".md": "runbook",
        ".txt": "documentation",
        ".yaml": "manifest",
        ".yml": "manifest",
    }
    return mapping.get(suffix)


def _infer_metadata_from_path(path: Path, base_path: Path) -> DocumentMetadata:
    """Infer basic metadata from file path and name."""
    relative = path.relative_to(base_path)
    source = relative.as_posix()
    name_lower = path.stem.lower()

    service: str | None = None
    if "inference" in name_lower:
        service = "inference-worker"
    elif "keda" in name_lower:
        service = "keda-scaler"

    document_type = _infer_document_type(path)
    if "postmortem" in name_lower:
        document_type = "postmortem"
    elif "runbook" in name_lower:
        document_type = "runbook"

    version: str | None = None
    status: str | None = None
    if "v1" in name_lower and "runbook" in name_lower:
        version = "1.0"
        status = "deprecated"
    elif name_lower == "keda-runbook":
        version = "2.0"
        status = "current"

    return DocumentMetadata(
        source=source,
        document_type=document_type,
        service=service,
        version=version,
        status=status,
    )


def validate_document_path(path: Path, base_path: Path, settings: Settings) -> Path:
    """
    Validate that a path is safe to read.

    Rejects path traversal and unsupported extensions.
    """
    resolved_base = base_path.resolve()
    resolved_path = path.resolve()

    if not str(resolved_path).startswith(str(resolved_base)):
        raise DocumentLoadError(f"Path traversal rejected: {path}")

    if resolved_path.suffix.lower() not in settings.allowed_extensions:
        raise DocumentLoadError(f"Unsupported file extension: {resolved_path.suffix}")

    if not resolved_path.is_file():
        raise DocumentLoadError(f"File not found: {path}")

    size = resolved_path.stat().st_size
    if size > settings.max_document_size_bytes:
        raise DocumentLoadError(
            f"File exceeds maximum size ({size} > {settings.max_document_size_bytes}): {path}"
        )

    return resolved_path


def load_document_text(path: Path, base_path: Path, settings: Settings | None = None) -> str:
    """Load and return the text content of a validated document."""
    settings = settings or get_settings()
    validated = validate_document_path(path, base_path, settings)
    return validated.read_text(encoding="utf-8")


def discover_documents(base_path: Path, settings: Settings | None = None) -> list[Path]:
    """Discover all supported documents under base_path recursively."""
    settings = settings or get_settings()
    resolved_base = base_path.resolve()
    if not resolved_base.is_dir():
        raise DocumentLoadError(f"Documents directory not found: {base_path}")

    documents: list[Path] = []
    for path in sorted(resolved_base.rglob("*")):
        if path.is_file() and path.suffix.lower() in settings.allowed_extensions:
            documents.append(path)
    return documents


def make_chunk_id(source: str, chunk_number: int, text: str) -> str:
    """Create a deterministic chunk ID as a UUID string (required by Qdrant)."""
    payload = f"{source}|{chunk_number}|{text}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return str(uuid.UUID(digest[:32]))
