"""Ollama HTTP client for text generation."""

import httpx

from app.config import Settings, get_settings
from app.logging_config import get_logger

logger = get_logger(__name__)


class OllamaError(Exception):
    """Raised when Ollama generation fails."""


class OllamaClient:
    """HTTP client for Ollama's generate API."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._base_url = self._settings.ollama_url.rstrip("/")

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> str:
        """Generate a completion from Ollama."""
        url = f"{self._base_url}/api/generate"
        payload = {
            "model": self._settings.ollama_model,
            "system": system_prompt,
            "prompt": user_prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.ollama_timeout_seconds,
            ) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            logger.error("Ollama request timed out")
            raise OllamaError(
                f"Ollama request timed out after {self._settings.ollama_timeout_seconds}s"
            ) from exc
        except httpx.HTTPStatusError as exc:
            logger.error("Ollama HTTP error: %s", exc.response.status_code)
            raise OllamaError(f"Ollama returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            logger.error("Ollama connection error: %s", exc)
            raise OllamaError(
                f"Cannot connect to Ollama at {self._base_url}. "
                "Ensure Ollama is running and OLLAMA_URL is correct."
            ) from exc

        answer = data.get("response", "")
        if not answer:
            raise OllamaError("Ollama returned an empty response")

        return str(answer).strip()

    async def is_available(self) -> bool:
        """Check if Ollama is reachable."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self._base_url}/api/tags")
                return response.status_code == 200
        except httpx.RequestError:
            return False
