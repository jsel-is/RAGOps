"""Heading slug helpers for stable chunk logical identifiers."""

import re

_HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+)$")


def heading_to_slug(heading_line: str) -> str:
    match = _HEADING_PATTERN.match(heading_line.strip())
    if not match:
        return ""
    title = match.group(2).strip().lower()
    slug = re.sub(r"[^\w\s-]", "", title)
    return re.sub(r"[\s_]+", "-", slug).strip("-")


def section_slug(section_text: str, fallback: str) -> str:
    first_line = section_text.splitlines()[0] if section_text else ""
    slug = heading_to_slug(first_line)
    return slug or fallback


def section_heading_text(section_text: str, fallback_slug: str) -> str:
    """Return the human-readable heading for a section, falling back to the slug."""
    first_line = section_text.splitlines()[0] if section_text else ""
    match = _HEADING_PATTERN.match(first_line.strip())
    if match:
        return match.group(2).strip()
    return fallback_slug.replace("-", " ").strip()


def build_embedding_text(source: str, heading: str, body: str) -> str:
    """Prefix chunk body with filename and section heading for retrieval embedding."""
    header = f"{source} | {heading}".strip(" |")
    return f"{header}\n\n{body}" if header else body


def make_logical_id(
    source: str, section_slug: str, part_index: int = 0, part_count: int = 1
) -> str:
    base = f"{source}#{section_slug}"
    if part_count <= 1:
        return base
    return f"{base}-part{part_index + 1}"
