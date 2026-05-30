#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

curl -sS -X POST http://127.0.0.1:8088/api/runs \
  -H 'Content-Type: application/json' \
  --data-binary @examples/agi_minimax_100.json | python -m json.tool
