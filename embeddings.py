"""embeddings.py - one embed() seam, two backends.

  hash : deterministic bag-of-words hashing embedding. No key, no network, fully
         reproducible. Lexical (shared tokens -> similar vectors), which is strong
         on this corpus (borough names, indicator names, periods). Proves the
         pipeline today.
  nim  : NVIDIA NeMo Retriever embeddings (nv-embedqa-e5-v5, 1024D) via the
         OpenAI-compatible endpoint. The real semantic embedder for the demo/Spark.

Selected by config.EMBED_MODE. Strict on dimension: no silent cross-dim fallback.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request

import numpy as np

import config

_TOKEN = re.compile(r"[a-z0-9]+")


def _hash_embed(text: str, dim: int) -> np.ndarray:
    v = np.zeros(dim, dtype=np.float32)
    for tok in _TOKEN.findall(text.lower()):
        h = int(hashlib.md5(tok.encode(), usedforsecurity=False).hexdigest(), 16)
        v[h % dim] += 1.0
    n = float(np.linalg.norm(v))
    return v / n if n else v


def _nim_embed(texts: list[str], input_type: str) -> list[np.ndarray]:
    body = {"model": config.NIM_EMBED_MODEL, "input": texts,
            "input_type": input_type, "truncate": "END"}
    req = urllib.request.Request(config.EMBED_BASE_URL + "/embeddings",
                                 data=json.dumps(body).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {config.NIM_API_KEY}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.load(r)
    out = [np.asarray(it["embedding"], dtype=np.float32) for it in d["data"]]
    for v in out:
        if len(v) != config.NIM_EMBED_DIM:
            raise SystemExit(f"NIM returned {len(v)}D, expected {config.NIM_EMBED_DIM}D "
                             f"(set NIM_EMBED_DIM for this model)")
    return out


def embed(texts: list[str], input_type: str = "passage") -> np.ndarray:
    """texts -> (N, EMBED_DIM) float32 matrix. input_type is 'passage' at ingest,
    'query' at ask-time (asymmetric retrieval; NIM honors it, hash ignores it)."""
    if config.EMBED_MODE == "nim":
        if not config.NIM_API_KEY:
            raise SystemExit("EMBED_MODE=nim but NVIDIA_API_KEY is not set")
        # batch to keep request bodies sane
        rows: list[np.ndarray] = []
        for i in range(0, len(texts), 64):
            rows += _nim_embed(texts[i:i + 64], input_type)
        return np.vstack(rows)
    return np.vstack([_hash_embed(t, config.HASH_DIM) for t in texts])


def embed_one(text: str, input_type: str = "query") -> np.ndarray:
    return embed([text], input_type)[0]
