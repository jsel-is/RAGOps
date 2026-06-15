"""Generation service using retrieved context."""

import re

from app.generation.ollama_client import OllamaClient, OllamaError
from app.generation.prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE, format_context
from app.logging_config import get_logger
from app.models.domain import RetrievedChunk

logger = get_logger(__name__)

_INSUFFICIENT_PATTERNS = [
    r"insufficient evidence",
    r"not enough evidence",
    r"cannot determine",
    r"unable to determine",
    r"no relevant sources",
    r"evidence is insufficient",
]


class GenerationService:
    """Generates cited answers from retrieved chunks."""

    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self._ollama = ollama_client or OllamaClient()

    def _build_context(self, chunks: list[RetrievedChunk]) -> str:
        tuples = [
            (c.citation_label, c.chunk.metadata.source, c.chunk.text) for c in chunks
        ]
        return format_context(tuples)

    def _detect_insufficient_evidence(self, answer: str, chunks: list[RetrievedChunk]) -> bool:
        if not chunks:
            return True
        answer_lower = answer.lower()
        return any(re.search(pattern, answer_lower) for pattern in _INSUFFICIENT_PATTERNS)

    async def generate_answer(
        self,
        question: str,
        retrieved_chunks: list[RetrievedChunk],
    ) -> tuple[str, bool]:
        if not retrieved_chunks:
            return (
                "Summary\n"
                "The retrieved evidence is insufficient to answer this question.\n\n"
                "Evidence\n"
                "No relevant document chunks were retrieved.\n\n"
                "Likely causes\n"
                "Unknown — no matching documentation was found.\n\n"
                "Recommended next checks\n"
                "- Verify documents have been ingested.\n"
                "- Broaden the query or adjust retrieval filters.\n\n"
                "Uncertainty\n"
                "High — no source evidence available.",
                True,
            )

        context = self._build_context(retrieved_chunks)
        user_prompt = USER_PROMPT_TEMPLATE.format(question=question, context=context)

        try:
            answer = await self._ollama.generate(SYSTEM_PROMPT, user_prompt)
        except OllamaError:
            raise

        insufficient = self._detect_insufficient_evidence(answer, retrieved_chunks)
        return answer, insufficient
