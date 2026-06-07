#!/usr/bin/env bash
# bootstrap.sh - one command to set up a fresh clone: venv + deps + index.
# Works offline (deterministic index) or online (NVIDIA semantic embeddings if your key is set).
#
#   git clone https://github.com/Krishna-kai/AskLondon && cd AskLondon
#   ./bootstrap.sh
#   .venv/bin/python -m streamlit run chat_app.py
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Python venv + deps (target: 3.12)"
if command -v uv >/dev/null 2>&1; then
  # uv is the robust path: pins 3.12 and needs no ensurepip (some 3.12 builds ship it broken).
  [ -d .venv ] || uv venv .venv --python 3.12 || uv venv .venv
  uv pip install -p .venv/bin/python -q -r requirements.txt
else
  if [ ! -d .venv ]; then
    # Pick a Python whose venv actually yields a working pip. A few 3.12 standalone builds
    # have a broken ensurepip, so probe and fall through instead of failing on the first.
    PY=""
    for cand in python3.12 python3.11 python3.13 python3; do
      c="$(command -v "$cand" 2>/dev/null || true)"
      [ -n "$c" ] || continue
      rm -rf .venv_probe
      if "$c" -m venv .venv_probe >/dev/null 2>&1 && [ -x .venv_probe/bin/pip ]; then
        PY="$c"; rm -rf .venv_probe; break
      fi
      rm -rf .venv_probe
    done
    [ -n "$PY" ] || { echo "No Python with a working venv+pip found. Install uv (https://docs.astral.sh/uv) or Python 3.11/3.12."; exit 1; }
    "$PY" -m venv .venv
  fi
  .venv/bin/python -m pip install -q -U pip
  .venv/bin/python -m pip install -q -r requirements.txt
fi

echo "==> .env"
if [ ! -f .env ]; then
  cp .env.example .env
  echo "    created .env - add your NVIDIA_API_KEY (and ElevenLabs key for voice)."
fi

echo "==> Build the index"
if grep -q '^NVIDIA_API_KEY=nvapi-' .env && ! grep -q 'REPLACE' .env; then
  EMBED_MODE=nim LLM_MODE=nim .venv/bin/python ingest.py
else
  echo "    (no real NVIDIA key yet -> building an offline index; add the key and re-run ingest.py)"
  EMBED_MODE=hash LLM_MODE=test .venv/bin/python ingest.py --verify
fi

echo ""
echo "Ready. Start the chat app:"
echo "  .venv/bin/python -m streamlit run chat_app.py     # http://localhost:8501"
