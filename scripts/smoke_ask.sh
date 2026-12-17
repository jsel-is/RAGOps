#!/usr/bin/env bash
# Ask a running RAGOps a few questions and check that real answers come back.
# Checks the response structure, not the wording, which varies between runs.
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000}"
REQUEST_TIMEOUT="${REQUEST_TIMEOUT:-1860}"

questions=(
  "Why did the inference worker oscillate between 2 and 20 replicas?"
  "What is the minimum replica count for inference-worker?"
  "Who was the on-call engineer for the oscillation incident?"
)

for question in "${questions[@]}"; do
  printf '\n## %s\n\n' "$question"
  start=$SECONDS
  response=$(jq -n --arg question "$question" '{question: $question}' |
    curl --fail-with-body -sS --max-time "$REQUEST_TIMEOUT" -X POST "$API_URL/ask" \
      -H 'Content-Type: application/json' -d @-) || {
    echo "Request failed: $response"
    exit 1
  }
  jq -r '.answer' <<<"$response"
  printf '\n_%s seconds, %s sources_\n' "$((SECONDS - start))" "$(jq '.sources | length' <<<"$response")"
  if ! jq -e '(.answer | length) > 0 and (.sources | length) > 0' <<<"$response" >/dev/null; then
    echo "Expected an answer with sources, got: $response"
    exit 1
  fi
done
