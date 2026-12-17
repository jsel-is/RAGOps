#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
DEMO_DIR="$ROOT/demo"
API_URL="${API_URL:-http://localhost:8000}"
OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:4b}"

mkdir -p "$DEMO_DIR"

log() { printf '\n==> %s\n' "$*"; }

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

wait_for_url() {
  local url="$1"
  local label="$2"
  local max_attempts="${3:-60}"
  local attempt=1
  while [ "$attempt" -le "$max_attempts" ]; do
    if curl -sf "$url" >/dev/null 2>&1; then
      echo "  $label is ready"
      return 0
    fi
    sleep 2
    attempt=$((attempt + 1))
  done
  echo "Timed out waiting for $label ($url)" >&2
  return 1
}

save_json() {
  local outfile="$1"
  local payload="$2"
  curl -sf -X POST "$API_URL$3" \
    -H "Content-Type: application/json" \
    -d "$payload" | "$PYTHON" -m json.tool > "$outfile"
  echo "  saved $outfile"
}

require_cmd curl
require_cmd docker

if [ ! -x "$PYTHON" ]; then
  echo "Create a venv first: python3.12 -m venv .venv && make install" >&2
  exit 1
fi

log "Checking Qdrant"
wait_for_url "http://localhost:6333/collections" "Qdrant"

log "Checking Ollama and model: $OLLAMA_MODEL"
if ! curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Ollama is not running. Start it with: ollama serve" >&2
  exit 1
fi

if ! "$PYTHON" -c "import json,urllib.request; tags=json.load(urllib.request.urlopen('http://localhost:11434/api/tags')); names=[m['name'] for m in tags.get('models',[])]; assert any('$OLLAMA_MODEL' in n for n in names)" 2>/dev/null; then
  log "Pulling Ollama model $OLLAMA_MODEL (first time may take a few minutes)"
  ollama pull "$OLLAMA_MODEL"
fi

log "Writing demo metadata"
cat > "$DEMO_DIR/metadata.txt" <<EOF
RAGOps demo run
Date: $(date -u +"%Y-%m-%dT%H:%M:%SZ")
API_URL: $API_URL
OLLAMA_MODEL: $OLLAMA_MODEL
EMBEDDING_MODEL: sentence-transformers/all-MiniLM-L6-v2
QDRANT_URL: ${QDRANT_URL:-http://localhost:6333}
EOF

if ! curl -sf "$API_URL/health" >/dev/null 2>&1; then
  log "Starting API in background (first ingest loads embedding model)"
  export QDRANT_URL="${QDRANT_URL:-http://localhost:6333}"
  export OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"
  export OLLAMA_MODEL="$OLLAMA_MODEL"
  nohup "$PYTHON" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 \
    > "$DEMO_DIR/api.log" 2>&1 &
  echo "$!" > "$DEMO_DIR/api.pid"
  wait_for_url "$API_URL/health" "RAGOps API" 90
else
  log "API already running at $API_URL"
fi

log "Health check"
curl -sf "$API_URL/health" | "$PYTHON" -m json.tool > "$DEMO_DIR/health.json"

log "Ingesting documents"
save_json "$DEMO_DIR/ingest_response.json" '{"force": true}' "/ingest"

log "Search demos (retrieval only)"
save_json "$DEMO_DIR/search_oscillation.json" \
  '{"query": "Why is the deployment oscillating between 2 and 20 replicas?"}' \
  "/search"

save_json "$DEMO_DIR/search_min_replicas.json" \
  '{"query": "What is the minimum replica count for inference-worker?"}' \
  "/search"

save_json "$DEMO_DIR/search_multiple_autoscalers.json" \
  '{"query": "What happens when multiple autoscalers control one workload?"}' \
  "/search"

log "Ask demos (retrieval + generation)"
save_json "$DEMO_DIR/ask_oscillation.json" \
  '{"question": "Why did the inference worker oscillate between 2 and 20 replicas?"}' \
  "/ask"

save_json "$DEMO_DIR/ask_similar_incident.json" \
  '{"question": "What previous incident had similar oscillation symptoms?"}' \
  "/ask"

log "Evaluation metrics"
set +e
(
  export QDRANT_URL="${QDRANT_URL:-http://localhost:6333}"
  export OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"
  export OLLAMA_MODEL="$OLLAMA_MODEL"
  "$PYTHON" -m app.evaluation.runner --output-json "$DEMO_DIR/evaluation_report.json"
) | tee "$DEMO_DIR/evaluation_report.txt"
eval_exit=$?
set -e
if [ "$eval_exit" -ne 0 ]; then
  log "Evaluation thresholds not met (exit $eval_exit) — see evaluation_report.txt"
  exit "$eval_exit"
fi

log "Optional test run"
if [ "${RUN_TESTS:-0}" = "1" ]; then
  "$PYTHON" -m pytest tests/ -q 2>&1 | tee "$DEMO_DIR/test_output.txt"
fi

log "Done. Demo artifacts in demo/"
ls -la "$DEMO_DIR"
