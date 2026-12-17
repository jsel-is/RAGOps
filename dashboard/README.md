# Dashboard

A desktop app that shows the RAGOps evaluation, runs it, and charts the live API.

![The dashboard](screenshot.png)

```bash
make dashboard
```

It opens with the results saved in [`demo/`](../demo/), so nothing else has to be running.

## Live

![The Live tab](live.png)

Charts of the running API, read from its Prometheus metrics every 5 seconds: requests, answer time, search time and failures. **Start everything** starts Qdrant, loads the documents and runs the API. **Ask a question** sends a real request, so you can watch it arrive in the charts.

History lasts 15 minutes and is lost when the app closes. This is for demos and local work; a deployed service should use Prometheus and Grafana.

An API that the app starts is stopped with the app. Qdrant keeps running, and you can stop it with `docker compose down`. If the API is already running, for example through Docker Compose, the app uses that one. Set `RAGOPS_API_URL` if it is not on `http://localhost:8000`.

## Running the evaluation

You need the Python environment from the [main README](../README.md#development).

| Button | What it runs | Also needs |
|--------|--------------|------------|
| Start Qdrant and load documents | Starts Qdrant with Docker Compose and ingests the documents | Docker |
| Test search | `python -m app.evaluation.runner` | Qdrant |
| Test answers | `python -m app.evaluation.answers` | Qdrant and Ollama |

Start Qdrant again after restarting Docker or your computer. Loading the documents again is safe and picks up any edits.

New results are kept in the app's own data folder, so a run never changes the files in `demo/`. Switch between **Saved in repo** and **Latest run** at the top. Cancelling a run keeps the earlier results.

## How it works

- `src/main.js` opens the window, reads the result files and checks Qdrant and Ollama.
- `src/runner.js` starts the evaluation commands and reports progress.
- `src/renderer/live-data.js` turns the API's counters into chart series, like PromQL's `increase()`.
- `src/preload.cjs` is the only link between the window and the rest. The window has no Node.js access, and can start only the API and the three jobs above.
- `src/renderer/` draws the screen with plain HTML, CSS and SVG. Metrics come from the Python reports and are not recalculated.

Run the tests with `npm test`.
