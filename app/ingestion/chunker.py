"""Structure-aware document chunking."""

import re
from pathlib import Path
from typing import NamedTuple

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
_FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})")


class Section(NamedTuple):
    """A document section and the headings it is nested under."""

    slug: str
    text: str
    context: str = ""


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


def _split_markdown_sections(text: str) -> list[Section]:
    """Split on headings, keeping each section's parent headings as context.

    Headings with no body of their own are not emitted: they carry no evidence, but
    match queries strongly and would push real content out of the results. Lines
    starting with "#" inside fenced code blocks are comments, not headings.
    """
    sections: list[Section] = []
    ancestors: list[tuple[int, str]] = []
    heading: str | None = None
    body: list[str] = []
    fence: str | None = None

    def flush() -> None:
        content = "\n".join(body).strip()
        if content:
            section_text = f"{heading}\n\n{content}" if heading else content
            slug = section_slug(section_text, f"section-{len(sections)}")
            context = "\n".join(line for _, line in ancestors)
            sections.append(Section(slug, section_text, context))

    for line in text.splitlines():
        marker = _FENCE_PATTERN.match(line)
        if fence is not None:
            stripped = line.strip()
            if marker and stripped == stripped[0] * len(stripped) and stripped.startswith(fence):
                fence = None
            body.append(line)
            continue
        if marker:
            fence = marker.group(1)
            body.append(line)
            continue

        match = _HEADING_PATTERN.match(line)
        if match is None:
            body.append(line)
            continue

        flush()
        if heading is not None:
            ancestors.append((len(heading) - len(heading.lstrip("#")), heading))
        level = len(match.group(1))
        ancestors = [item for item in ancestors if item[0] < level]
        heading = line.strip()
        body = []

    flush()
    return sections


def _chunk_section_parts(
    section: Section,
    metadata: DocumentMetadata,
    max_chars: int,
    overlap: int,
    chunk_number_start: int,
) -> tuple[list[DocumentChunk], int]:
    chunks: list[DocumentChunk] = []
    chunk_number = chunk_number_start
    prefix = f"{section.context}\n\n" if section.context else ""
    # Leave room for the parent headings so chunks stay within max_chars.
    body_max_chars = max(max_chars - len(prefix), max_chars // 2)
    parts = _split_with_overlap(section.text, body_max_chars, overlap)
    heading = section_heading_text(section.text, section.slug)

    for part_index, part in enumerate(parts):
        if not part.strip():
            continue
        chunk_number += 1
        logical_id = make_logical_id(
            metadata.source,
            section.slug,
            part_index,
            len(parts),
        )
        chunk_text = f"{prefix}{part}"
        chunks.append(
            DocumentChunk(
                id=make_chunk_id(metadata.source, chunk_number, chunk_text),
                logical_id=logical_id,
                text=chunk_text,
                chunk_number=chunk_number,
                metadata=metadata,
                embedding_text=build_embedding_text(metadata.source, heading, chunk_text),
            )
        )

    return chunks, chunk_number


def _chunk_sections(
    sections: list[Section],
    metadata: DocumentMetadata,
    max_chars: int,
    overlap: int,
) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    chunk_number = 0

    for section in sections:
        if not section.text.strip():
            continue
        section_chunks, chunk_number = _chunk_section_parts(
            section,
            metadata,
            max_chars,
            overlap,
            chunk_number,
        )
        chunks.extend(section_chunks)

    return chunks


def _chunk_with_settings(
    sections: list[Section],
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
        sections = [Section(section_slug(text.strip(), "section-0"), text.strip())]
    return _chunk_with_settings(sections, metadata, settings)


def chunk_plain_text(
    text: str,
    metadata: DocumentMetadata,
    settings: Settings,
) -> list[DocumentChunk]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs and text.strip():
        paragraphs = [text.strip()]
    sections = [Section(f"paragraph-{i}", p) for i, p in enumerate(paragraphs)]
    return _chunk_with_settings(sections, metadata, settings)


def _yaml_documents_to_sections(text: str) -> list[Section]:
    documents = list(yaml.safe_load_all(text))
    sections: list[Section] = []

    for index, doc in enumerate(documents):
        if doc is None:
            continue
        if isinstance(doc, dict):
            kind = doc.get("kind", "Resource")
            name = doc.get("metadata", {}).get("name", "unknown")
            header = f"# {kind}/{name}"
            body = yaml.safe_dump(doc, sort_keys=False)
            slug = f"{kind.lower()}-{name}".replace("_", "-")
            sections.append(Section(slug, f"{header}\n{body}".strip()))
        else:
            sections.append(
                Section(f"resource-{index}", yaml.safe_dump(doc, sort_keys=False).strip())
            )

    return sections


def chunk_yaml(text: str, metadata: DocumentMetadata, settings: Settings) -> list[DocumentChunk]:
    sections = _yaml_documents_to_sections(text)
    if not sections and text.strip():
        sections = [Section(section_slug(text.strip(), "section-0"), text.strip())]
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
    sections = [Section(section_slug(text.strip(), "section-0"), text.strip())]
    return _chunk_with_settings(sections, metadata, settings)
