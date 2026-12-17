# Evaluation dashboard

A desktop app that shows the RAGOps evaluation and can run it.

![The dashboard](screenshot.png)

```bash
make dashboard
```

It opens with the results saved in [`demo/`](../demo/), so nothing else has to be running.

## Running the evaluation

You need the Python environment from the [main README](../README.md#development).

| Button | What it runs | Also needs |
|--------|--------------|------------|
| Start and load documents | Starts Qdrant with Docker Compose and ingests the documents | Docker |
| Test search | `python -m app.evaluation.runner` | Qdrant |
| Test answers | `python -m app.evaluation.answers` | Qdrant and Ollama |

New results are kept in the app's own data folder, so a run never changes the files in `demo/`. Switch between **Saved in repo** and **Latest run** at the top. Cancelling a run keeps the earlier results.

## How it works

- `src/main.js` opens the window, reads the result files and checks Qdrant and Ollama.
- `src/runner.js` starts the evaluation commands and reports progress.
- `src/preload.cjs` is the only link between the window and the rest. The window has no Node.js access, and can start only the three jobs above.
- `src/renderer/` draws the screen with plain HTML, CSS and SVG. Metrics come from the Python reports and are not recalculated.

Run the tests with `npm test`.
