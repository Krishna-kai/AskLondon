#!/usr/bin/env bash
# push_to_spark.sh <host-id> - copy this project to an NVIDIA DGX Spark and set it up there.
#
#   ssh-copy-id nvidia@my-spark.local    # one-time: passwordless SSH (asks for the box password once)
#   ./push_to_spark.sh my-spark          # rsync the project + bootstrap on the box
#
# Then on the box (ssh nvidia@my-spark.local):
#   cd ~/AskLondon && ./serve_model.sh    # serve Nemotron on :8000 (own terminal)
#   cd ~/AskLondon && ./deploy_spark.sh   # ingest + verify + run the app on :8501
set -euo pipefail
HOST="${1:?usage: ./push_to_spark.sh <host-id>   e.g. ./push_to_spark.sh my-spark}"
SPARK="nvidia@${HOST}.local"
DEST="AskLondon"

echo "==> Copy project to ${SPARK}:~/${DEST}"
rsync -az --delete \
  --exclude '.venv/' --exclude 'index/' --exclude '__pycache__/' --exclude '.git/' --exclude '.env' \
  ./ "${SPARK}:${DEST}/"

echo "==> Bootstrap on the Spark (venv + deps + offline index)"
ssh "${SPARK}" "cd ${DEST} && bash bootstrap.sh"

echo ""
echo "Done. Now SSH in and serve + deploy:"
echo "  ssh ${SPARK}"
echo "  cd ${DEST} && nano .env          # set NVIDIA_API_KEY + NIM_BASE_URL=http://localhost:8000/v1"
echo "  ./serve_model.sh                 # (its own terminal)"
echo "  ./deploy_spark.sh                # ingest + verify + app on :8501"
