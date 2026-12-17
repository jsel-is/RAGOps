"""Tests for structured answer generation."""

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.config import Settings
from app.generation import ollama_client
from app.generation.ollama_client import OllamaClient, OllamaError
from app.generation.service import GenerationService
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk


def _chunk(label: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            id=label,
            logical_id=f"{label}.md#section",
            text="content",
            chunk_number=1,
            metadata=DocumentMetadata(source=f"{label}.md"),
        ),
        similarity_score=0.8,
        citation_label=label,
    )


def _reply(**overrides: Any) -> str:
    reply = {
        "check": "Asks for the window; S2 states it.",
        "evidence": [{"fact": "The window was 60 seconds.", "source": "S2"}],
        "summary": "The window was too short.",
        "likely_causes": ["Short window"],
        "next_checks": [],
        "uncertainty": "",
        "answer_found": True,
    }
    return json.dumps(reply | overrides)


def _service(reply: str) -> tuple[GenerationService, AsyncMock]:
    client = MagicMock()
    client.generate = AsyncMock(return_value=reply)
    return GenerationService(ollama_client=client), client.generate


async def test_answer_is_rendered_with_citations() -> None:
    service, _ = _service(_reply())
    answer, insufficient = await service.generate_answer("why?", [_chunk("S1"), _chunk("S2")])
    assert "Summary\nThe window was too short." in answer
    assert "- The window was 60 seconds. [S2]" in answer
    assert "Recommended next checks\nNone stated." in answer
    assert "Asks for the window" not in answer
    assert insufficient is False


async def test_deprecated_sources_are_marked_for_the_model() -> None:
    service, generate = _service(_reply())
    old = _chunk("S1")
    old.chunk.metadata.status = "deprecated"
    await service.generate_answer("why?", [old, _chunk("S2")])
    prompt = generate.call_args.args[1]
    assert "[S1] source=S1.md status=DEPRECATED" in prompt
    assert "[S2] source=S2.md\n" in prompt


async def test_model_decides_whether_evidence_is_missing() -> None:
    """The flag follows answer_found, whatever words the answer uses."""
    service, _ = _service(_reply(summary="The sources do not name them.", answer_found=False))
    assert (await service.generate_answer("who?", [_chunk("S1")]))[1] is True

    service, _ = _service(_reply(uncertainty="Insufficient evidence about the cause."))
    assert (await service.generate_answer("what?", [_chunk("S1")]))[1] is False


async def test_only_retrieved_sources_can_be_cited() -> None:
    service, generate = _service(_reply())
    await service.generate_answer("why?", [_chunk("S1"), _chunk("S2")])
    schema = generate.call_args.args[2]
    source = schema["properties"]["evidence"]["items"]["properties"]["source"]
    assert source["enum"] == ["S1", "S2"]


async def test_truncated_json_is_reported_as_ollama_error() -> None:
    service, _ = _service(_reply()[:40])
    with pytest.raises(OllamaError, match="incomplete or invalid"):
        await service.generate_answer("why?", [_chunk("S1")])


async def test_no_chunks_skips_the_model() -> None:
    service, generate = _service(_reply())
    _, insufficient = await service.generate_answer("why?", [])
    assert insufficient is True
    generate.assert_not_called()


async def test_request_disables_thinking_and_sends_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"response": "{}"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        ollama_client.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )
    schema = {"type": "object"}
    await OllamaClient(Settings()).generate("system", "user", schema)
    assert sent["think"] is False
    assert sent["format"] == schema
    assert sent["options"]["num_predict"] == ollama_client.MAX_OUTPUT_TOKENS
