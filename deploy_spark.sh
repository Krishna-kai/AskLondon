#!/usr/bin/env bash
# deploy_spark.sh - Ask London, END TO END on ONE DGX Spark.
#
# The operating model: when we deploy, ingestion AND everything happens on the Spark.
#   model (already serving via serve_model.sh)
#     -> ingest London data ON THE SPARK (fetch -> NVIDIA embed -> Milvus + graph)
#     -> verify (healthcheck + tests)
#     -> launch the app
# Nothing is pre-baked on a laptop and copied over; the box does the whole thing.
#
#   ./serve_model.sh &              # 1. long-lived model server (separate)
#   ./deploy_spark.sh               # 2. ingest + test + run, all local
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-./.venv/bin/python}"     # the venv built by bootstrap.sh (NOT system python)

# ── all-local config (override via env / .env). Assumes the NIM stack is up      ─
# (./nim_stack.sh up  -> LLM:8000, embed:8001). For a no-embedding-server run,
# set EMBED_MODE=hash and skip EMBED_BASE_URL.
export NIM_BASE_URL="${NIM_BASE_URL:-http://localhost:8000/v1}"          # local Nemotron LLM NIM
export NIM_MODEL="${NIM_MODEL:-nvidia/nemotron-3-nano}"                  # match the served NIM name
export SQL_NIM_MODEL="${SQL_NIM_MODEL:-$NIM_MODEL}"                      # SQL lane model (needs clean tool-calling)
export EMBED_BASE_URL="${EMBED_BASE_URL:-http://localhost:8001/v1}"      # local embedding NIM
export NIM_EMBED_MODEL="${NIM_EMBED_MODEL:-nvidia/llama-3.2-nv-embedqa-1b-v2}"
export EMBED_MODE="${EMBED_MODE:-nim}"
export STORE_MODE="${STORE_MODE:-local}"   # numpy store: validated, ARM-safe, ample at this scale
export LLM_MODE="${LLM_MODE:-nim}"

echo "== 1/4  wait for the model to be healthy =="
"$PY" doctor.py --wait-model

echo "== 2/4  ingest London data ON THE SPARK (fetch -> NVIDIA embed -> store + graph + SQL) =="
"$PY" ingest.py --fetch --verify

echo "== 3/4  verify the deployment (healthcheck + acceptance tests) =="
"$PY" doctor.py
"$PY" tests.py

echo "== 4/4  launch Ask London (v2 chat UI) =="
exec "$PY" -m streamlit run chat_app.py --server.port 8501 --server.address 0.0.0.0
