# Demo outputs


| File | Description |
|------|-------------|
| `metadata.txt` | Run timestamp, model names, endpoints |
| `health.json` | API + Qdrant health |
| `ingest_response.json` | Document ingestion summary |
| `search_*.json` | Raw retrieval results |
| `ask_*.json` | RAG answers with source citations |
| `evaluation_report.txt` | Hit@k, Recall@k, MRR on 53 questions |


## Latest run (after lexical rerank + heading-prefixed embeddings)

| Metric | Value | Threshold | Result |
|--------|-------|-----------|--------|
| Source Hit Rate@1 | 0.340 | 0.10 | PASS |
| Source Hit Rate@5 | 0.755 | 0.70 | PASS |
| Source Recall@5 | 0.736 | 0.70 | PASS |
| MRR | 0.664 | 0.50 | PASS |
| Answerable chunk Hit@5 | 0.628 | 0.70 | FAIL |
| Stale chunk failures | 0 | 0 | PASS |
| **Overall** | | | **FAIL** |

The gate is intentionally strict: answerable chunk Hit@5 must reach 0.70.
The patch lifted it from 0.395 to 0.628 (and removed all stale-chunk failures),
but section-level ranking still falls short of the bar — a cross-encoder reranker
or stronger embeddings are the next step. See `evaluation_report.txt` for
per-question details and the failure taxonomy.
