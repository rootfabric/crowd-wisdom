#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -f .env ]; then
  set -a
  source .env
  set +a
else
  echo "No .env found. Copy .env.example to .env first."
  exit 1
fi

curl -sS "$OPENCODE_LLM_PROXY_BASE_URL/models" \
  -H "Authorization: Bearer $OPENCODE_LLM_PROXY_API_KEY" | python -m json.tool
