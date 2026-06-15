"""Structure-aware document chunking."""

import re
from pathlib import Path

import yaml

from app.config import Settings, get_settings
from app.ingestion.loader import _infer_metadata_from_path, make_chunk_id
from app.ingestion.slug import (
    build_embedding_text,
    make_logical_id,
    section_heading_text,
    section_slug,
)
from app.models.domain import DocumentChunk, DocumentMetadata

_HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def _split_with_overlap(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _split_markdown_sections(text: str) -> list[tuple[str, str]]:
    lines = text.splitlines()
    sections: list[tuple[str, str]] = []
    current: list[str] = []
    section_index = 0

    for line in lines:
        if _HEADING_PATTERN.match(line) and current:
            body = "\n".join(current).strip()
            if body:
                slug = section_slug(body, f"section-{section_index}")
                sections.append((slug, body))
                section_index += 1
            current = [line]
        else:
            current.append(line)

    if current:
        body = "\n".join(current).strip()
        if body:
            slug = section_slug(body, f"section-{section_index}")
            sections.append((slug, body))

    return sections


def _chunk_section_parts(
    section_slug: str,
    section_text: str,
    metadata: DocumentMetadata,
    max_chars: int,
    overlap: int,
    chunk_number_start: int,
) -> tuple[list[DocumentChunk], int]:
    chunks: list[DocumentChunk] = []
    chunk_number = chunk_number_start
    parts = _split_with_overlap(section_text, max_chars, overlap)
    heading = section_heading_text(section_text, section_slug)

    for part_index, part in enumerate(parts):
        if not part.strip():
            continue
        chunk_number += 1
        logical_id = make_logical_id(
            metadata.source,
            section_slug,
            part_index,
            len(parts),
        )
        chunks.append(
            DocumentChunk(
                id=make_chunk_id(metadata.source, chunk_number, part),
                logical_id=logical_id,
                text=part,
                chunk_number=chunk_number,
                metadata=metadata,
                embedding_text=build_embedding_text(metadata.source, heading, part),
            )
        )

    return chunks, chunk_number


def _chunk_sections(
    sections: list[tuple[str, str]],
    metadata: DocumentMetadata,
    max_chars: int,
    overlap: int,
) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    chunk_number = 0

    for slug, section in sections:
        if not section.strip():
            continue
        section_chunks, chunk_number = _chunk_section_parts(
            slug,
            section,
            metadata,
            max_chars,
            overlap,
            chunk_number,
        )
        chunks.extend(section_chunks)

    return chunks


def _chunk_with_settings(
    sections: list[tuple[str, str]],
    metadata: DocumentMetadata,
    settings: Settings,
) -> list[DocumentChunk]:
    return _chunk_sections(
        sections,
        metadata,
        settings.chunk_max_chars,
        settings.chunk_overlap_chars,
    )


def chunk_markdown(
    text: str,
    metadata: DocumentMetadata,
    settings: Settings,
) -> list[DocumentChunk]:
    sections = _split_markdown_sections(text)
    if not sections and text.strip():
        sections = [(section_slug(text.strip(), "section-0"), text.strip())]
    return _chunk_with_settings(sections, metadata, settings)


def chunk_plain_text(
    text: str,
    metadata: DocumentMetadata,
    settings: Settings,
) -> list[DocumentChunk]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs and text.strip():
        paragraphs = [text.strip()]
    sections = [(f"paragraph-{i}", p) for i, p in enumerate(paragraphs)]
    return _chunk_with_settings(sections, metadata, settings)


def _yaml_documents_to_sections(text: str) -> list[tuple[str, str]]:
    documents = list(yaml.safe_load_all(text))
    sections: list[tuple[str, str]] = []

    for index, doc in enumerate(documents):
        if doc is None:
            continue
        if isinstance(doc, dict):
            kind = doc.get("kind", "Resource")
            name = doc.get("metadata", {}).get("name", "unknown")
            header = f"# {kind}/{name}"
            body = yaml.safe_dump(doc, sort_keys=False)
            slug = f"{kind.lower()}-{name}".replace("_", "-")
            sections.append((slug, f"{header}\n{body}".strip()))
        else:
            sections.append((f"resource-{index}", yaml.safe_dump(doc, sort_keys=False).strip()))

    return sections


def chunk_yaml(text: str, metadata: DocumentMetadata, settings: Settings) -> list[DocumentChunk]:
    sections = _yaml_documents_to_sections(text)
    if not sections and text.strip():
        sections = [(section_slug(text.strip(), "section-0"), text.strip())]
    return _chunk_with_settings(sections, metadata, settings)


def chunk_document(
    path: Path,
    base_path: Path,
    text: str,
    settings: Settings | None = None,
) -> list[DocumentChunk]:
    settings = settings or get_settings()
    metadata = _infer_metadata_from_path(path, base_path)
    suffix = path.suffix.lower()

    if suffix == ".md":
        return chunk_markdown(text, metadata, settings)
    if suffix in {".yaml", ".yml"}:
        return chunk_yaml(text, metadata, settings)
    return chunk_plain_text(text, metadata, settings)


def chunk_text(
    text: str,
    metadata: DocumentMetadata,
    settings: Settings | None = None,
) -> list[DocumentChunk]:
    settings = settings or get_settings()
    if not text.strip():
        return []
    sections = [(section_slug(text.strip(), "section-0"), text.strip())]
    return _chunk_with_settings(sections, metadata, settings)
