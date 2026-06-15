"""Shared test fixtures."""

import pytest

from app.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> None:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def test_settings(tmp_path: pytest.TempPathFactory) -> Settings:
    base = tmp_path.mktemp("docs")
    return Settings(
        DOCUMENTS_PATH=base,
        QDRANT_URL="http://localhost:6333",
        EMBEDDING_MODEL="sentence-transformers/all-MiniLM-L6-v2",
    )
