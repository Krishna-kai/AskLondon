"""config.py - one place for env + run modes.

The SAME code runs two ways, chosen by env, so today's offline laptop build and
tomorrow's Spark build are one codebase:

  EMBED_MODE  hash  -> deterministic local embedding (no key, no network)
              nim   -> NVIDIA NeMo Retriever embeddings (needs NVIDIA_API_KEY)
  STORE_MODE  local -> numpy vector store on disk (no deps beyond numpy)
              milvus-> Milvus-lite (needs pymilvus; tomorrow / Spark)
  LLM_MODE    test  -> deterministic evidence-assembled draft (no key)
              nim   -> Nemotron via OpenAI-compatible endpoint (cloud or Spark)

Mirrors the project's LONDON_LLM_MODE=test philosophy: prove the plumbing offline,
then flip to NIM + Milvus + local Nemotron on the Spark by changing .env only.
"""
import os


def load_env(path: str = ".env") -> None:
    # .env lives at the repo root (self-contained standalone project)
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


load_env()

_have_key = os.getenv("NVIDIA_API_KEY", "").startswith("nvapi-")

# ── modes (auto-detect, override via env) ─────────────────────────────────────
EMBED_MODE = os.getenv("EMBED_MODE", "nim" if _have_key else "hash")
STORE_MODE = os.getenv("STORE_MODE", "local")
LLM_MODE = os.getenv("LLM_MODE", "nim" if _have_key else "test")

# ── NIM (OpenAI-compatible; cloud today, Spark tomorrow) ──────────────────────
# rstrip trailing slash so callers can join "/chat/completions" without doubling the slash.
NIM_BASE_URL = os.getenv("NIM_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
NIM_API_KEY = os.getenv("NVIDIA_API_KEY", "")
# Locked demo model: Nemotron-Nano-9B (simple, stable, fits the Spark with room).
# Stretch upgrade is Nemotron-3-Super NVFP4 (NEMOTRON_REVIEW.md Section 4) - more
# capable, more complex (nightly vLLM + NVFP4). Override NIM_MODEL to switch.
NIM_MODEL = os.getenv("NIM_MODEL", "nvidia/nvidia-nemotron-nano-9b-v2")
# The SQL lane passes a SQL string as a tool argument, which needs RELIABLE tool-calling.
# Nano-9B-v2 does this cleanly (validated); a bigger reasoning model (e.g. Super 49B) can
# malform the tool-call JSON and then fabricate a result. So the SQL lane gets its OWN model
# knob: pin it via SQL_NIM_MODEL. Defaults to NIM_MODEL for a single-model setup.
SQL_NIM_MODEL = os.getenv("SQL_NIM_MODEL", NIM_MODEL)
NIM_EMBED_MODEL = os.getenv("NIM_EMBED_MODEL", "nvidia/nv-embedqa-e5-v5")
# embeddings can live on a SEPARATE local endpoint on the Spark (the chat model and
# the embedding model are different servers). Defaults to the chat endpoint.
EMBED_BASE_URL = os.getenv("EMBED_BASE_URL", NIM_BASE_URL).rstrip("/")

# ── embedding dimensions ──────────────────────────────────────────────────────
HASH_DIM = int(os.getenv("HASH_DIM", "256"))
NIM_EMBED_DIM = int(os.getenv("NIM_EMBED_DIM", "1024"))   # nv-embedqa-e5-v5 = 1024
EMBED_DIM = NIM_EMBED_DIM if EMBED_MODE == "nim" else HASH_DIM

# ── paths ─────────────────────────────────────────────────────────────────────
# package-local data/ (self-contained standalone repo); override with LONDON_DATA_DIR
DATA_DIR = os.getenv("LONDON_DATA_DIR", "data")
INDEX_DIR = os.getenv("INDEX_DIR", "index")
# dimension-specific so the hash (256D) and NIM (1024D) indexes never collide - a
# query embedded in one mode can never be searched against a store built in another.
STORE_PATH = os.path.join(INDEX_DIR, f"store_{EMBED_DIM}d")   # -> store_<dim>d.npz + .json
GRAPH_PATH = os.path.join(INDEX_DIR, "graph.json")            # graph is value-based, mode-independent
FACTS_DB = os.path.join(INDEX_DIR, "london_facts.duckdb")     # the SQL lane's table (exact aggregates)


def banner() -> str:
    sql = "" if SQL_NIM_MODEL == NIM_MODEL else f"  SQL_MODEL={SQL_NIM_MODEL}"
    return (f"[ask-london] EMBED_MODE={EMBED_MODE} ({EMBED_DIM}D)  "
            f"STORE_MODE={STORE_MODE}  LLM_MODE={LLM_MODE}  MODEL={NIM_MODEL}{sql}")
