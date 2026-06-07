# Deploy on an NVIDIA DGX Spark (greenfield, fully local)

Ask London is designed to run **entirely on one DGX Spark** - the box fetches the data, embeds
it, serves Nemotron via NIM containers, and answers. Nothing is pre-baked elsewhere. The same
code runs on a laptop against cloud NIM; moving to the Spark is an env change, not a code change.

**Validated config (cloud NIM, 2026-06-06):** `NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2`
and `SQL_NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2`. Nano-9B-v2 tool-calls cleanly on both
lanes; Super 49B malforms SQL tool-call JSON and must be kept off the compute lane.

---

## Greenfield deploy sequence (ordered)

### Step 0 - (laptop) push the project to the Spark

```bash
# One-time: copy your SSH public key so you never type the box password again
ssh-copy-id nvidia@<spark-hostname>

# Rsync the project and run bootstrap on the box
./push_to_spark.sh <spark-hostname>    # syncs files and runs ./bootstrap.sh on the box
```

`push_to_spark.sh` syncs the repo (excluding `.env`, `index/`, `graphify-out/`) and runs
`bootstrap.sh` on the Spark (creates the venv + installs deps). The index is built on the box
at ingest time, not copied from the laptop.

### Step 1 - Inventory the box

SSH in and confirm the prerequisites:

```bash
ssh nvidia@<spark-hostname>

nvidia-smi                             # confirm GPU is visible (GB10 Blackwell)
docker run --rm --gpus all ubuntu nvidia-smi   # confirm Docker + GPU passthrough
df -h /                                # >=100 GB free for model profiles + index
curl -s https://nvcr.io >/dev/null && echo ok  # outbound HTTPS to nvcr.io
```

Expected: GB10 listed, Docker GPU test passes, several TB free (4 TB SSD on the Spark),
outbound HTTPS reachable.

### Step 2 - Authenticate with NGC

```bash
# Your NGC API key (from build.nvidia.com -> User -> Setup -> API Key)
export NGC_API_KEY=<your-ngc-key>

# Log in to the NIM container registry
docker login nvcr.io --username='$oauthtoken' --password="$NGC_API_KEY"
```

The `NGC_API_KEY` (or `NVIDIA_API_KEY` if they share a key) is also needed by the NIM containers
at runtime and by the app. Add it to `.env` on the box in Step 4.

### Step 3 - Start the NIM stack

```bash
cd ~/AskLondon     # or wherever push_to_spark.sh synced to
export NGC_API_KEY=<your-ngc-key>

./nim_stack.sh up
```

This starts four co-resident NIM containers (first run downloads model profiles - allow 10-20 min):

| Container | Port | Purpose |
|---|---|---|
| `nim-llm` | `:8000` | Nemotron LLM (reasoning + tool-calling) |
| `nim-embed` | `:8001` | NeMo Retriever embeddings |
| `nim-rerank` | `:8002` | Reranker (optional, for retrieval quality) |
| `nim-safety` | `:8003` | Content safety guardrail (optional) |

Memory budget on 128 GB unified: Nano LLM ~18 GB + embed ~4 GB + rerank ~4 GB + safety ~16 GB
= ~42 GB. Leaves ~86 GB headroom. Super-3 120B NVFP4 stretch = ~70 GB.

> **One open item:** the LLM NIM image tag (`LLM_NIM` in `nim_stack.sh`) is set to
> `nvcr.io/nim/nvidia/nemotron-3-nano:1` - confirm the exact tag for your model version on
> [build.nvidia.com](https://build.nvidia.com) before first run.

```bash
# Wait until the LLM is serving (blocks until /v1/models answers):
.venv/bin/python doctor.py --wait-model
```

### Step 4 - Configure .env

```bash
cp .env.example .env
```

Edit `.env` with the Spark-local endpoints:

```
NVIDIA_API_KEY=<your-ngc-or-nvidia-api-key>

NIM_BASE_URL=http://localhost:8000/v1
EMBED_BASE_URL=http://localhost:8001/v1
NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2
SQL_NIM_MODEL=nvidia/nvidia-nemotron-nano-9b-v2

EMBED_MODE=nim
STORE_MODE=local
LLM_MODE=nim
```

**`SQL_NIM_MODEL` note:** keep this on Nano-9B-v2 even if you upgrade `NIM_MODEL` to a bigger
model. Super 49B malforms the SQL tool-call JSON (empty args) and must not be used on the
compute lane. Nano-9B-v2 is confirmed clean on both lanes.

### Step 5 - Deploy end to end

```bash
./deploy_spark.sh
```

This runs, all local, in order:

1. `doctor.py --wait-model` - blocks until the LLM NIM is healthy
2. `ingest.py --fetch --verify` - fetches London open data, builds NVIDIA embeddings, writes
   the vector store + civic entity graph + DuckDB SQL facts table, all on the Spark
3. `doctor.py` - full healthcheck (index + model + embed endpoints)
4. `tests.py` - acceptance assertions
5. `streamlit run chat_app.py --server.port 8501 --server.address 0.0.0.0` - the chat app

Open `http://<spark-hostname>:8501` to use the app.

---

## What runs where (one Spark)

```
DGX Spark (GB10 Grace Blackwell, 128 GB unified, 4 TB SSD, ARM64)
├─ nim-llm     (Nemotron-Nano-9B-v2)          NIM  :8000  (nim_stack.sh)
├─ nim-embed   (llama-3.2-nv-embedqa-1b-v2)   NIM  :8001  (nim_stack.sh)
├─ nim-rerank  (llama-nemotron-rerank-1b-v2)   NIM  :8002  (nim_stack.sh, optional)
├─ nim-safety  (llama-3.1-nemotron-safety-8b)  NIM  :8003  (nim_stack.sh, optional)
├─ vector store + civic graph + DuckDB facts        local disk (index/)
└─ Ask London chat app                         :8501  (deploy_spark.sh)
   ElevenLabs voice = the only off-box hop (their cloud, optional)
```

---

## Scripts reference

| Script | Does |
|---|---|
| `push_to_spark.sh <host>` | Rsync project to Spark + run bootstrap.sh on the box |
| `nim_stack.sh up/down` | Start/stop the co-resident NIM stack (LLM + embed + rerank + safety) |
| `bootstrap.sh` | Create venv + install deps + copy .env.example if missing |
| `deploy_spark.sh` | Wait for model + ingest + tests + launch app on :8501 |
| `doctor.py [--wait-model]` | Healthcheck: index + model + embed endpoints |
| `tests.py` | Acceptance assertions ("test the pipeline" gate at each stage) |
| `benchmark.py` | Concurrent load test: TTFT + per-stream + aggregate tok/s |
| `monitor.sh` | Live GPU utilisation / memory / power (demo screen) |

---

## Laptop -> Spark = env only

Every inference path routes through `config.py`. The three tiers are a pure env change:

| Variable | Laptop (cloud NIM) | Spark (local NIM) | Offline |
|---|---|---|---|
| `LLM_MODE` | `nim` | `nim` | `test` |
| `EMBED_MODE` | `nim` | `nim` | `hash` |
| `NIM_BASE_URL` | `https://integrate.api.nvidia.com/v1` | `http://localhost:8000/v1` | (unused) |
| `EMBED_BASE_URL` | same as NIM_BASE_URL | `http://localhost:8001/v1` | (unused) |
| `NIM_MODEL` | `nvidia/nvidia-nemotron-nano-9b-v2` | same | (unused) |
| `SQL_NIM_MODEL` | `nvidia/nvidia-nemotron-nano-9b-v2` | same | (unused) |
| `STORE_MODE` | `local` | `local` | `local` |

No application code changes between tiers.

---

## Push the box (optional, best-use)

Once the stack is up and the app is running, push the hardware:

```bash
.venv/bin/python benchmark.py   # concurrent TTFT + tok/s under load
./monitor.sh                    # live GPU util / memory / power in terminal
```

For the stretch goal: change `LLM_NIM` in `nim_stack.sh` to the Super-3 120B NVFP4 image and
restart. Nano-9B-v2 is the reliable fallback.
