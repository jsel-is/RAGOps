# RAGOps

Retrieval-Augmented Generation for Kubernetes and MLOps incident diagnosis.

RAGOps ingests operational documentation (runbooks, postmortems, manifests, alert descriptions) and answers evidence-based questions with source citations. The focus is **production RAG engineering**: measurable retrieval quality, observability, and a domain-relevant corpus.

**Live demo artifacts:** [`demo/`](demo/) (search/ask JSON + full evaluation report from `make demo`)


| Theme | How RAGOps demonstrates it |
|-------|---------------------------|
| **Rigorous evaluation** | 53-question golden set, graded relevance, answerability checks, failure taxonomy — [full methodology](docs/METHODOLOGY.md) |
| **Honest failure analysis** | Source Hit@5 ~76% but chunk Hit@5 ~32%; dominant mode is `wrong_section` — reported, not hidden |
| **No LLM-as-judge** | Objective retrieval metrics; avoids non-reproducible auto-scores |
| **Grounded generation** | Mandatory citations, `Uncertainty` section, explicit insufficient-evidence handling |
| **Untrusted retrieval** | Prompt treats source docs as evidence, not instructions (prompt-injection awareness) |


| Area | What this repo shows |
|------|----------------------|
| **RAG as a system** | Separate ingest, retrieve, generate, and evaluate stages — not a single opaque chain |
| **Offline evaluation** | 53-question golden set with distractors, graded relevance, and answerability checks — no LLM-as-judge |
| **Operational domain** | KEDA replica oscillation, HPA vs KEDA, metric smoothing, postmortem remediation |
| **Production hygiene** | FastAPI service, Docker Compose, Prometheus metrics, pytest + mypy + ruff, CI |
| **Honest metrics** | Reports source-level *and* chunk-level retrieval; discusses failure modes openly |

## Architecture

```mermaid
flowchart LR
    Docs[Documents] --> Loader
    Loader --> Chunker
    Chunker --> Embed[Embedding Model]
    Embed --> Qdrant[(Qdrant)]
    Query[User Query] --> Retriever
    Retriever --> Embed
    Retriever --> Qdrant
    Retriever --> Context[Retrieved Context]
    Context --> Ollama[Ollama LLM]
    Ollama --> Answer[Cited Answer]
```

**Pipeline stages (separate modules):**

1. **Ingestion** — load, structure-aware chunk, embed, store in Qdrant
2. **Retrieval** — embed query, vector search, deduplicate, cap per-source diversity, assign citation labels `[S1]…`
3. **Generation** — Ollama produces structured answers from retrieved context only
4. **Evaluation** — retrieval metrics without an LLM judge

#
## Evaluation

Retrieval evaluation is **separate from generation**. It measures whether the right evidence is retrieved, not whether the LLM writes a good answer. This is deliberate: generation quality without grounded retrieval is not trustworthy for incident diagnosis.

### Latest results (`make demo`, 53 questions)

| Metric | Value | Threshold | Notes |
|--------|-------|-----------|-------|
| Source Hit@1 | 0.15 | 0.10 | Right *file* ranked first ~15% of the time |
| Source Hit@5 | 0.76 | 0.70 | Right file in top-5 ~76% |
| Source Recall@5 | 0.75 | 0.70 | Fraction of expected sources found |
| MRR | 0.55 | 0.50 | Mean reciprocal rank of first relevant source |
| Chunk Hit@5 | 0.32 | — | Right *section* in top-5 (stricter) |
| Unique-source Recall@5 | 0.93 | — | Often finds correct file but wrong section |
| Answerability accuracy | 1.00 | — | Unanswerable questions handled correctly |


1. **Source vs chunk gap (76% vs 32% Hit@5)** — The system often retrieves the correct runbook/postmortem but ranks the wrong section first (e.g. `#what-happened` instead of `#root-cause`). This is a real failure mode for incident RAG and motivates reranking / better embeddings.

2. **Thresholds are calibrated to this corpus** — Not industry benchmarks. They encode "don't regress below current baseline" for CI/demo gating, not "production-ready retrieval."

3. **No LLM judge** — Metrics are objective and reproducible. Generation quality is illustrated via `demo/ask_*.json`, not auto-scored.

4. **Answerability at 1.0** — 10 unanswerable questions; retrieval correctly avoids false evidence. Important for ops tools where "I don't know" is better than hallucination.

5. **Failure taxonomy** — eval report classifies failures (`wrong_section`, `version_confusion`, etc.). See [methodology doc](docs/METHODOLOGY.md).

### Metrics reference

**Source-level** (filename): Hit@k, Recall@k, Precision@k, MRR — whether the right *document* appears.

**Chunk-level** (`source#section` logical IDs): same metrics but only counts chunks in `relevant_chunk_ids`. A relevant file with the wrong section does not count.

**Ranking**: nDCG@5 supports graded relevance via the `relevance` field in the dataset.

**Diversity**: unique-source recall, average unique sources@5, max source concentration — reported but not used for pass/fail.

**Answerability**: for `answerable: false` questions, retrieval should not return labelled relevant chunks.

`evaluation_data/questions.json` contains 53 questions including distractor documents, unanswerable cases, paraphrases, and version-supersession scenarios (`keda-runbook-v1.md` vs current runbook).

### Retrieval diversity settings

| Variable | Default |
|----------|---------|
| `RETRIEVAL_CANDIDATE_K` | 20 |
| `RETRIEVAL_TOP_K` | 5 |
| `MAX_CHUNKS_PER_SOURCE` | 2 |
| `NEAR_DUPLICATE_SIMILARITY_THRESHOLD` | 0.95 |


## Design decisions

| Decision | Rationale |
|----------|-----------|
| Plain Python, no LangChain | Keeps retrieval logic visible and debuggable |
| Sentence Transformers + Qdrant | Simple, well-understood embedding and vector search stack |
| Ollama for generation | Local, configurable LLM without cloud API dependency |
| Separate `/search` and `/ask` | Retrieval can be inspected independently of generation |
| Structure-aware chunking | Preserves Markdown headings and YAML resource boundaries |
| Deterministic chunk IDs | Enables skip-on-re-ingest without duplicates |
| Citation labels in retrieval layer | Generation receives pre-labeled sources |
| No LLM judge in evaluation v1 | Objective retrieval metrics only; no fabricated quality scores |


## Planned improvements

- Cross-encoder reranking after vector retrieval
- Hybrid search (BM25 + dense vectors)
- Incremental ingestion with content-hash change detection
- LLM-based evaluation with human-reviewed golden answers
- OpenTelemetry tracing alongside Prometheus metrics
