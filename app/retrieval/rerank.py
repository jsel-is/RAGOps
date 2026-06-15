"""Lightweight lexical reranker applied on top of vector candidates.

Combines the existing dense similarity score with exact token overlap between the
query and each chunk's heading and body. No model download; purely lexical so it
is fast and deterministic.
"""

import re

from app.models.domain import RetrievedChunk

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")

# Weights are intentionally small so lexical signal breaks near-ties in the dense
# score rather than overriding strong semantic matches.
HEADING_OVERLAP_WEIGHT = 0.15
BODY_OVERLAP_WEIGHT = 0.05


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(text.lower()))


def _heading_tokens(logical_id: str) -> set[str]:
    _, _, section = logical_id.partition("#")
    return _tokenize(section.replace("-", " "))


def _overlap_ratio(query_tokens: set[str], target_tokens: set[str]) -> float:
    if not query_tokens or not target_tokens:
        return 0.0
    return len(query_tokens & target_tokens) / len(query_tokens)


def rerank_score(query_tokens: set[str], item: RetrievedChunk) -> float:
    heading_overlap = _overlap_ratio(query_tokens, _heading_tokens(item.chunk.logical_id))
    body_overlap = _overlap_ratio(query_tokens, _tokenize(item.chunk.text))
    return (
        item.similarity_score
        + HEADING_OVERLAP_WEIGHT * heading_overlap
        + BODY_OVERLAP_WEIGHT * body_overlap
    )


def rerank(query: str, candidates: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Return candidates reordered by dense score plus lexical overlap (stable)."""
    query_tokens = _tokenize(query)
    return sorted(
        candidates,
        key=lambda item: rerank_score(query_tokens, item),
        reverse=True,
    )
