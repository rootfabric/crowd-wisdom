#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

python - <<'PY'
import json
from pathlib import Path
payload = json.loads(Path('examples/agi_minimax_10.json').read_text(encoding='utf-8'))
payload['use_mock'] = True
Path('/tmp/crowd_wisdom_mock_payload.json').write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
PY

curl -sS -X POST http://127.0.0.1:8088/api/runs \
  -H 'Content-Type: application/json' \
  --data-binary @/tmp/crowd_wisdom_mock_payload.json | python -m json.tool
