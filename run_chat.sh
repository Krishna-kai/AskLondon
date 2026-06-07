#!/usr/bin/env bash
# run_chat.sh - launch the v2 chat UI with the live NIM path.
cd "$(dirname "$0")"
export EMBED_MODE=nim STORE_MODE=local LLM_MODE=nim
export NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2
PY="$(test -x ./.venv/bin/python && echo ./.venv/bin/python || echo python3)"
exec "$PY" -m streamlit run chat_app.py \
  --server.port 8503 --server.address 127.0.0.1 --server.headless true
