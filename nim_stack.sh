#!/usr/bin/env bash
# nim_stack.sh - bring up the co-resident Nemotron NIM stack on the Spark (the "push the
# box" + best-use-of-Nemotron move): LLM + embeddings + rerank + safety, all local.
#
# Memory budget (of 128 GB): LLM ~18-70 GB (Nano vs Super) + embed ~4 + rerank ~4 + safety ~16.
# Prereqs:  export NGC_API_KEY=...   &&   docker login nvcr.io   (user: $oauthtoken)
#
#   ./nim_stack.sh up        # pull + start all NIMs
#   ./nim_stack.sh down      # stop them
set -euo pipefail
CACHE="${HOME}/.cache/nim"; mkdir -p "$CACHE"

# Images. CONFIRM the LLM image/tag for your model on build.nvidia.com / NGC.
# Embed/rerank/safety are the ids verified in the Nemotron repo.
LLM_NIM="${LLM_NIM:-nvcr.io/nim/nvidia/nemotron-3-nano:1}"
EMBED_NIM="nvcr.io/nim/nvidia/llama-3.2-nv-embedqa-1b-v2:1.10.1"
RERANK_NIM="nvcr.io/nim/nvidia/llama-nemotron-rerank-1b-v2:1.10.0"
SAFETY_NIM="nvcr.io/nim/nvidia/llama-3.1-nemotron-safety-guard-8b-v3:latest"

_run() {  # name image host_port
  docker run -d --rm --gpus all --name "$1" \
    -e NGC_API_KEY="${NGC_API_KEY:?export NGC_API_KEY and docker login nvcr.io}" \
    -v "$CACHE:/opt/nim/.cache" -p "$3:8000" "$2"
}

case "${1:-up}" in
  up)
    echo "Starting NIM stack (first run pulls images + downloads model profiles)..."
    _run nim-llm    "$LLM_NIM"    8000   # LLM        -> NIM_BASE_URL   :8000
    _run nim-embed  "$EMBED_NIM"  8001   # embeddings -> EMBED_BASE_URL :8001
    _run nim-rerank "$RERANK_NIM" 8002   # rerank (optional)
    _run nim-safety "$SAFETY_NIM" 8003   # safety (optional guardrail)
    echo "Up: LLM:8000  embed:8001  rerank:8002  safety:8003"
    echo "Wait until ready:  ./.venv/bin/python doctor.py --wait-model"
    ;;
  down)
    docker stop nim-llm nim-embed nim-rerank nim-safety 2>/dev/null || true
    echo "stopped."
    ;;
  *) echo "usage: ./nim_stack.sh [up|down]"; exit 2;;
esac
