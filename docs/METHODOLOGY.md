# Evaluation Methodology

This document describes how RAGOps is evaluated and why the design choices matter for **reliable, grounded AI systems** — the kind of engineering Anthropic and similar labs care about.

## Problem

Incident diagnosis assistants must:

1. Retrieve the **right evidence** from noisy operational corpora (runbooks, postmortems, distractors).
2. **Refuse to answer** when evidence is insufficient — not confabulate.
3. **Cite sources** so humans can verify claims.
4. Treat retrieved text as **untrusted data**, not instructions (prompt injection via docs).

RAGOps is a controlled testbed for these properties in a Kubernetes/MLOps domain.

## What we measure (and what we do not)

### Measured: retrieval quality (objective)

| Metric family | Question it answers |
|---------------|---------------------|
| Source Hit@k / Recall@k | Did we find the right *document*? |
| Chunk Hit@k / MRR | Did we find the right *section*? |
| nDCG@5 | Are higher-relevance sections ranked higher? (graded labels) |
| Answerability accuracy | On unanswerable questions, did retrieval avoid false evidence? |
| Failure taxonomy | *Why* did retrieval fail? (wrong section vs wrong source vs version confusion) |

### Not measured in v1: generation quality via LLM-as-judge

**Deliberate choice.** LLM judges are:

- Non-reproducible across model versions
- Correlated with the model being evaluated
- Easy to over-trust in portfolio projects

Generation behavior is illustrated qualitatively in `demo/ask_*.json`. The structured prompt requires an **Uncertainty** section and explicit insufficient-evidence statements.

**Future work:** human-reviewed golden answers + token-level citation overlap checks.

## Dataset design (`evaluation_data/questions.json`)

53 questions across **six categories**:

| Category | Count (approx.) | Purpose |
|----------|-----------------|---------|
| Core incident queries | ~25 | Root cause, remediation, config facts |
| Paraphrases | ~8 | Robustness to wording |
| Distractor traps | ~10 | Similar but wrong docs (ECS, GKE, legacy services) |
| Version supersession | ~3 | `keda-runbook-v1.md` vs current runbook |
| Unanswerable | 10 | Facts not in corpus (region, P99, on-call name, …) |
| Ambiguous queries | ~5 | Broad questions where multiple sections compete |

Each answerable question includes:

- `relevant_sources` — file-level ground truth
- `relevant_chunk_ids` — section-level ground truth (`source#heading-slug`)
- `relevance` — optional graded labels for nDCG (0–3)
- `required_facts` — documentation for future generation eval

Each unanswerable question includes:

- `answerable: false`
- `expected_behavior: insufficient_evidence`

## Failure taxonomy

After each eval run, `error_analysis` classifies answerable failures:

| Mode | Meaning | Typical fix |
|------|---------|-------------|
| `correct` | Expected chunk in top-k | — |
| `wrong_section` | Right file, wrong heading ranked first | Reranker, better embeddings, heading-aware retrieval |
| `wrong_source` | Distractor or unrelated doc ranked | Hybrid search, metadata filters |
| `version_confusion` | Superseded doc (v1/legacy) without current source | Deprecate old docs at ingest, metadata boosting |
| `stale_chunk_id` | Legacy UUID chunks in vector store | `force: true` re-ingest |
| `empty_retrieval` | No chunks returned | Threshold tuning, corpus gap |

Dominant failure mode in baseline runs: **`wrong_section`** — the system finds the postmortem but ranks `#what-happened` above `#root-cause`. This 76% vs 32% source/chunk gap is the central result.

## Safety-aligned generation design

See `app/generation/prompts.py`:

1. **Grounding** — answer only from retrieved sources; cite `[S1]` labels.
2. **Epistemic humility** — mandatory `Uncertainty` section; state insufficient evidence explicitly.
3. **Hypothesis separation** — distinguish confirmed evidence from likely causes.
4. **Untrusted retrieval** — ignore instructions embedded in source documents (prompt injection awareness).
5. **Safe defaults** — do not recommend destructive commands as defaults.

These are prompt-level guardrails, not formal guarantees. Production systems would add output validation and retrieval filtering.

## Reproducibility

```bash
cp .env.example .env
make compose-up
ollama pull qwen3:4b
make demo                    # full pipeline + eval → demo/
make evaluate --output-json demo/evaluation_report.json
make test                    # unit tests for metrics + taxonomy
```

Pinned configuration in eval report output:

- Embedding model
- `retrieval_top_k`, `retrieval_candidate_k`, diversity caps
- Threshold values (baseline gates, not production SLOs)

## Hypotheses and next experiments

| Hypothesis | Experiment | Success criterion |
|------------|------------|-------------------|
| Cross-encoder reranking fixes `wrong_section` | Add `ms-marco-MiniLM-L-6-v2` reranker on top-20 candidates | Chunk Hit@5 ↑ without source Hit@5 ↓ |
| Hybrid BM25 helps distractor queries | Combine sparse + dense scores | `wrong_source` count ↓ |
| Stronger embeddings help section discrimination | Swap MiniLM → `bge-small-en-v1.5` | Chunk MRR ↑ on same dataset |
| Generation refuses when retrieval is weak | Score answers on unanswerable set | Human review: no fabricated facts |

## How to read results honestly

- **PASS** on thresholds means "no regression below calibrated baseline" — not "production ready."
- **Answerability 1.0** is retrieval-only; it does not prove the LLM refuses to answer (that's a separate eval).
- **High unique-source recall + low chunk recall** = "finds the right bookshelf, wrong chapter" — common RAG failure worth discussing in any research or fellowship interview.

## References in this repo

- `demo/evaluation_report.txt` — full per-query output + failure analysis
- `app/evaluation/metrics.py` — metric implementations
- `app/evaluation/error_analysis.py` — failure taxonomy
- `app/evaluation/answerability.py` — unanswerable question metrics
