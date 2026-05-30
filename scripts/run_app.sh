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

python -m uvicorn backend.app:app --host 0.0.0.0 --port 8088 --reload
