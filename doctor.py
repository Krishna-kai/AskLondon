"""doctor.py - preflight + deploy healthcheck.

  python doctor.py               # check index + model + embed endpoints
  python doctor.py --wait-model  # block until the local NIM is healthy (deploy step)

Used by deploy_spark.sh: wait for the model, then verify the index exists, before the
app goes live. Keeps "everything on the Spark" honest by checking each layer.
"""
from __future__ import annotations

import os
import sys
import time
import urllib.request

import config


def _http_ok(url: str, timeout: int = 3) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return 200 <= r.status < 500   # 200/401/404 all mean "server is answering"
    except Exception:
        return False


def index_ready() -> tuple[bool, str]:
    ok = os.path.exists(config.STORE_PATH + ".json") and os.path.exists(config.GRAPH_PATH)
    return ok, f"{config.STORE_PATH}.json + {config.GRAPH_PATH}"


def model_ready() -> tuple[bool, str]:
    if config.LLM_MODE != "nim":
        return True, "LLM_MODE=test (no model server needed)"
    url = config.NIM_BASE_URL.rstrip("/") + "/models"
    return _http_ok(url), url


def embed_ready() -> tuple[bool, str]:
    if config.EMBED_MODE != "nim":
        return True, f"EMBED_MODE={config.EMBED_MODE} (no embed server needed)"
    url = config.EMBED_BASE_URL.rstrip("/") + "/models"
    return _http_ok(url), url


def wait_model(timeout: int = 900) -> int:
    url = config.NIM_BASE_URL.rstrip("/") + "/models"
    print(f"waiting for model at {url} (up to {timeout}s) ...")
    start = time.time()
    while time.time() - start < timeout:
        if _http_ok(url):
            print("model endpoint is up")
            return 0
        time.sleep(5)
    print("ERROR: model did not come up in time")
    return 1


def main() -> int:
    if "--wait-model" in sys.argv:
        return wait_model()
    print(config.banner())
    bad = 0
    for name, (ok, detail) in [("index (store+graph)", index_ready()),
                               ("chat model endpoint", model_ready()),
                               ("embed endpoint", embed_ready())]:
        print(f"  {'OK  ' if ok else 'XX  '}{name}: {detail}")
        bad += 0 if ok else 1
    print("\nhealthy" if not bad else f"\n{bad} check(s) failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
