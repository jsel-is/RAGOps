# RAGOps

[![CI](https://github.com/jsel-is/RAGOps/actions/workflows/ci.yml/badge.svg)](https://github.com/jsel-is/RAGOps/actions/workflows/ci.yml)

Ask questions about Kubernetes incidents and get answers with citations from runbooks, postmortems and service docs.

RAGOps is a retrieval-augmented generation (RAG) service built in plain Python: FastAPI, Qdrant, Sentence Transformers and a local LLM through Ollama. The worked example is a KEDA autoscaling incident in which a worker flaps between 2 and 20 replicas.

**Scope:** RAGOps searches documentation. It does not connect to a cluster or read live metrics, and the 14 documents it ships with are synthetic, including distractors and one deprecated runbook.

## Quick start

You need Docker, Python 3.12+ and [Ollama](https://ollama.com).

```bash
cp .env.example .env
ollama pull qwen3:4b
docker compose up --build --detach --wait
```

```bash
curl -X POST localhost:8000/ingest -H 'Content-Type: application/json' -d '{"force": true}'
```

```bash
curl -X POST localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Why did the inference worker oscillate between 2 and 20 replicas?"}'
```

On Linux, start Ollama with `OLLAMA_HOST=0.0.0.0` so the container can reach it.

| Endpoint | Purpose |
|----------|---------|
| `POST /ingest` | Load, chunk, embed and store the documents |
| `POST /search` | Retrieval only, to inspect the evidence |
| `POST /ask` | Retrieval plus a cited answer |
| `GET /health` | API and Qdrant status |
| `GET /metrics` | Prometheus metrics |

## Architecture

```mermaid
flowchart LR
    Docs[Documents] --> Chunker
    Chunker --> Embed[Embedding model]
    Embed --> Qdrant[(Qdrant)]
    Query[Question] --> Search[Vector search]
    Qdrant --> Search
    Search --> Rerank[Lexical rerank]
    Rerank --> Diversity[Dedupe and cap per source]
    Diversity --> Ollama[Ollama LLM]
    Ollama --> Answer[Cited answer]
```

1. **Ingestion** splits Markdown on headings and YAML on resources. Each chunk keeps its parent headings, so it still says which service or incident it belongs to.
2. **Retrieval** takes 20 candidates from Qdrant, reranks them by word overlap, removes near-duplicates and returns at most 2 chunks per document.
3. **Generation** answers only from those chunks, cites them as `[S1]` and states what is uncertain.
4. **Evaluation** scores retrieval and missing-evidence detection separately.

## Evaluation

The test set has 53 questions: 43 answerable from the documents and 10 that are not.

### Retrieval

Measured on the 43 answerable questions. Full output: [`demo/evaluation_report.txt`](demo/evaluation_report.txt).

| Metric | Right file | Right section |
|--------|-----------|---------------|
| Hit@1 | 0.767 | 0.558 |
| Hit@5 | 0.953 | 0.791 |
| Recall@5 | 0.930 | 0.717 |
| MRR | 0.839 | 0.646 |

nDCG@5 is 0.642.

The main weakness is finding the right file but the wrong section: 7 of the 9 misses. CI fails if file Hit@1, file Hit@5, file MRR or section Hit@5 drops below its threshold in `.env.example`. The thresholds catch regressions on this corpus; they are not a claim about production quality.

### Detecting missing evidence

When the documents do not contain the answer, `/ask` should say so and set `insufficient_evidence`. This is one run of `qwen3:4b` over all 53 questions. Full answers: [`demo/answer_evaluation.json`](demo/answer_evaluation.json).

| Metric | Result | Better |
|--------|--------|--------|
| Missing evidence detected (unanswerable questions flagged) | 7 of 10 | Higher |
| False alarms (answerable questions flagged) | 5 of 43 | Lower |

The answers are better than the flag. All 10 unanswerable questions got a reply saying the information is missing: nine from the model and one fixed reply because nothing was retrieved. The flag missed three of them because it matches set phrases such as "insufficient evidence". Of the five false alarms, one was a correct answer and four were answers that failed to find what they needed.

See [the methodology](docs/METHODOLOGY.md) for definitions and limits.

## Development

```bash
python3.12 -m venv .venv && make install
```

| Command | What it does |
|---------|--------------|
| `make test`, `make lint`, `make typecheck` | The checks CI runs |
| `make evaluate` | Retrieval evaluation (needs Qdrant with documents ingested) |
| `make evaluate-answers` | Missing-evidence evaluation (also needs Ollama; slow on a laptop) |
| `make demo` | Regenerates most of [`demo/`](demo/) (needs Qdrant and Ollama) |

CI also builds the image, starts the Compose stack, ingests into an empty database and runs the retrieval evaluation.

## Design decisions

| Decision | Reason |
|----------|--------|
| No LangChain | Retrieval logic stays visible and easy to debug |
| Local LLM through Ollama | No cloud API or data leaving the machine |
| Separate `/search` and `/ask` | Shows whether a bad answer came from retrieval or generation |
| Deterministic chunk IDs | Unchanged chunks are skipped on re-ingest |
| No LLM judge | Retrieval scores stay reproducible |

## Known limitations

- The `insufficient_evidence` flag relies on matching phrases, so it misses some answers that say the information is missing.
- Answers took 45 seconds on average and up to 104 on a laptop with `qwen3:4b`. Requests fail after 120.
- Ingestion runs in the request and blocks other requests until it finishes.
- Re-ingesting an edited document without `force` leaves its old chunks in Qdrant.
- `/health` returns HTTP 200 even when Qdrant is down, so it is not a readiness check.
- Deprecated documents are labelled in metadata but not ranked lower.
- There is no authentication.

## Next steps

- Have the model return the insufficient-evidence flag as structured output
- Helm chart with separate liveness and readiness probes
- Reproduce the oscillation on a `kind` cluster and ingest its real events and metrics
- Compare a cross-encoder reranker and hybrid search against the current baseline
