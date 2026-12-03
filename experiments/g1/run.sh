#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${G1_PYTHON:-python3.12}"
if [[ "${1:-}" == --replay && $# -ge 2 && -x "$2/native/.venv/bin/python" ]]; then
  PYTHON="$2/native/.venv/bin/python"
fi
exec "$PYTHON" "$HERE/reader/ux/console.py" "$@"
