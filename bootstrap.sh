#!/usr/bin/env bash
# bootstrap.sh - one command to set up a fresh clone: venv + deps + index.
# Works offline (deterministic index) or online (NVIDIA semantic embeddings if your key is set).
#
#   git clone https://github.com/Krishna-kai/AskLondon && cd AskLondon
#   ./bootstrap.sh
#   .venv/bin/python -m streamlit run chat_app.py
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Python venv"
PY="$(command -v python3.12 || command -v python3)"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q -U pip
.venv/bin/python -m pip install -q -r requirements.txt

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
