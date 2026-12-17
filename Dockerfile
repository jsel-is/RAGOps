FROM python:3.12-slim

WORKDIR /app

# System deps for sentence-transformers / torch
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# CPU-only torch: the default Linux build pulls in several GB of CUDA libraries.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# The package build needs README.md (pyproject "readme") and app/ (wheel contents).
COPY pyproject.toml README.md ./
COPY app/ ./app/
RUN pip install --no-cache-dir .

COPY documents/ ./documents/
COPY evaluation_data/ ./evaluation_data/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import httpx; r=httpx.get('http://localhost:8000/health', timeout=5); r.raise_for_status()" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
