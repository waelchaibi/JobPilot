#!/usr/bin/env bash
# Isolated evaluation laboratory. Does not reset the development or test databases.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/backend"
export EVAL_DATABASE_URL="${EVAL_DATABASE_URL:-postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot_eval}"
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot}"
PYTHON="${PYTHON:-python}"
CMD="${1:-status}"
"$PYTHON" -m app.evaluation.cli "$CMD"
