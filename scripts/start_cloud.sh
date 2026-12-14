#!/usr/bin/env bash
set -euo pipefail

export PYTHONPATH="${PYTHONPATH:-/app/src}"

uvicorn galent.api:app --app-dir /app/src --host 0.0.0.0 --port 8000 &
exec streamlit run /app/app/streamlit_app.py \
  --server.port 7860 \
  --server.address 0.0.0.0 \
  --server.headless true
