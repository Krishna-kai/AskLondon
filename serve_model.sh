#!/usr/bin/env bash
# serve_model.sh - serve the Nemotron LLM via NIM on :8000 (OpenAI-compatible).
# A brand-new DGX Spark ships Docker but NOT vLLM, so we use NVIDIA's NIM container.
# Prereqs:  export NGC_API_KEY=...   &&   docker login nvcr.io   (username: $oauthtoken)
# For the full co-resident stack (LLM + embed + rerank + safety) use ./nim_stack.sh.
set -euo pipefail
: "${NGC_API_KEY:?export NGC_API_KEY, then run: docker login nvcr.io}"

# CONFIRM the exact LLM NIM image/tag for your model on build.nvidia.com / NGC.
# (nemotron-3-nano is explicit in the Nemotron repo; verify the Nano-9B-v2 image if you want that one.)
LLM_NIM="${LLM_NIM:-nvcr.io/nim/nvidia/nemotron-3-nano:1}"

mkdir -p "$HOME/.cache/nim"
exec docker run --rm --gpus all \
  -e NGC_API_KEY="$NGC_API_KEY" \
  -v "$HOME/.cache/nim:/opt/nim/.cache" \
  -p 8000:8000 "$LLM_NIM"
