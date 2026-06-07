#!/usr/bin/env bash
# run_app.sh - launch the Streamlit app with the live NIM path (cloud Nemotron today,
# local Spark tomorrow by changing these vars). Used by .claude/launch.json / preview.
cd "$(dirname "$0")"
export EMBED_MODE=nim STORE_MODE=local LLM_MODE=nim
export NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2
PY="$(test -x ./.venv/bin/python && echo ./.venv/bin/python || echo python3)"
exec "$PY" -m streamlit run app.py \
  --server.port 8502 --server.address 127.0.0.1 --server.headless true
