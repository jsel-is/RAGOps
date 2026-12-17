# Demo outputs

Results of a real run. `make demo` regenerates everything except `answer_evaluation.json`, which comes from `make evaluate-answers`.

| File | Contents |
|------|----------|
| `metadata.txt` | When it ran and with which models |
| `health.json`, `ingest_response.json` | API status and ingestion summary |
| `search_*.json` | Retrieval results |
| `ask_*.json` | Answers with their sources |
| `evaluation_report.txt`, `evaluation_report.json` | Retrieval metrics and every question's results |
| `answer_evaluation.json` | Missing-evidence metrics and every generated answer |

The main [README](../README.md#evaluation) explains the results.
