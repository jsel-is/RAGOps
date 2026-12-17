"""Generation service using retrieved context."""

from pydantic import ValidationError

from app.generation.answer import StructuredAnswer, answer_schema
from app.generation.ollama_client import OllamaClient, OllamaError
from app.generation.prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE, format_context
from app.logging_config import get_logger
from app.models.domain import RetrievedChunk

logger = get_logger(__name__)


class GenerationService:
    """Generates cited answers from retrieved chunks."""

    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self._ollama = ollama_client or OllamaClient()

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

        context = format_context(retrieved_chunks)
        user_prompt = USER_PROMPT_TEMPLATE.format(question=question, context=context)

        schema = answer_schema([chunk.citation_label for chunk in retrieved_chunks])
        raw = await self._ollama.generate(SYSTEM_PROMPT, user_prompt, schema)
        try:
            answer = StructuredAnswer.model_validate_json(raw)
        except ValidationError as exc:
            # Usually JSON cut off by the output limit.
            logger.error("Ollama returned an invalid answer: %s", exc)
            raise OllamaError("Ollama returned an incomplete or invalid answer") from exc

        return answer.to_text(), not answer.answer_found
