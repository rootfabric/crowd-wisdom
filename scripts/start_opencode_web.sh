#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENCODE_SERVER_MODE=web
python3 scripts/start_opencode_server.py
