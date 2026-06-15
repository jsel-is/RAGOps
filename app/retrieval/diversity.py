"""Post-retrieval diversity and deduplication controls."""

from difflib import SequenceMatcher

from app.models.domain import RetrievedChunk


def apply_diversity_controls(
    candidates: list[RetrievedChunk],
    top_k: int,
    max_chunks_per_source: int,
    near_duplicate_threshold: float,
    presorted: bool = False,
) -> list[RetrievedChunk]:
    if presorted:
        ranked = list(candidates)
    else:
        ranked = sorted(candidates, key=lambda item: item.similarity_score, reverse=True)

    seen_ids: set[str] = set()
    id_deduped: list[RetrievedChunk] = []
    for candidate in ranked:
        chunk_id = candidate.chunk.id
        if chunk_id in seen_ids:
            continue
        seen_ids.add(chunk_id)
        id_deduped.append(candidate)

    text_deduped: list[RetrievedChunk] = []
    for candidate in id_deduped:
        is_near_duplicate = False
        for existing in text_deduped:
            ratio = SequenceMatcher(None, existing.chunk.text, candidate.chunk.text).ratio()
            if ratio >= near_duplicate_threshold:
                is_near_duplicate = True
                break
        if not is_near_duplicate:
            text_deduped.append(candidate)

    source_counts: dict[str, int] = {}
    diversified: list[RetrievedChunk] = []
    for candidate in text_deduped:
        source = candidate.chunk.metadata.source
        count = source_counts.get(source, 0)
        if count >= max_chunks_per_source:
            continue
        source_counts[source] = count + 1
        diversified.append(candidate)
        if len(diversified) >= top_k:
            break

    return diversified
