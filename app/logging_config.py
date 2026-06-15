"""Structured logging configuration."""

import logging
import sys
from typing import Any

from app.config import get_settings


def setup_logging() -> None:
    """Configure root logger with structured format."""
    settings = get_settings()
    log_format = "%(asctime)s | %(levelname)s | %(name)s | %(request_id)s | %(message)s"

    class RequestIdFilter(logging.Filter):
        """Inject request_id into log records (defaults to '-' outside requests)."""

        def filter(self, record: logging.LogRecord) -> bool:
            if not hasattr(record, "request_id"):
                record.request_id = "-"
            return True

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(log_format))
    handler.addFilter(RequestIdFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("sentence_transformers").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)


def log_extra(request_id: str | None = None, **kwargs: Any) -> dict[str, Any]:
    """Build extra dict for structured logging."""
    extra: dict[str, Any] = dict(kwargs)
    if request_id is not None:
        extra["request_id"] = request_id
    return extra
