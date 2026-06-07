"""benchmark.py - push the LLM endpoint: fire concurrent requests, measure TTFT and
tokens/sec (per-stream and aggregate). The "we pushed the box" evidence.

Runs against whatever NIM_BASE_URL points at - cloud today, the local Spark NIM later.

  python benchmark.py --concurrency 8 --requests 24
"""
from __future__ import annotations

import argparse
import json
import queue
import statistics
import threading
import time
import urllib.request

import config

PROMPT = ("In two sentences, explain why income inequality between London boroughs "
          "matters for public policy.")


def _one(results: list, idx: int) -> None:
    body = {"model": config.NIM_MODEL,
            "messages": [{"role": "user", "content": PROMPT}],
            "max_tokens": 200, "temperature": 0.7, "stream": True}
    req = urllib.request.Request(config.NIM_BASE_URL + "/chat/completions",
                                 data=json.dumps(body).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {config.NIM_API_KEY}")
    req.add_header("Content-Type", "application/json")
    t0 = time.time()
    ttft = None
    toks = 0
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            for raw in r:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    d = json.loads(data)["choices"][0]["delta"]
                    delta = d.get("content") or d.get("reasoning_content")  # count both = true gen rate
                except Exception:  # noqa: BLE001
                    continue
                if delta:
                    if ttft is None:
                        ttft = time.time() - t0
                    toks += 1
        dt = time.time() - t0
        results[idx] = {"ok": True, "ttft": ttft, "total": dt, "toks": toks,
                        "tok_s": toks / dt if dt else 0}
    except Exception as e:  # noqa: BLE001
        results[idx] = {"ok": False, "err": repr(e)[:90]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--requests", type=int, default=24)
    a = ap.parse_args()
    print(config.banner())
    print(f"benchmark: {a.requests} requests @ concurrency {a.concurrency} -> {config.NIM_BASE_URL} ({config.NIM_MODEL})")

    results: list = [None] * a.requests
    q: queue.Queue = queue.Queue()
    for i in range(a.requests):
        q.put(i)

    def worker():
        while True:
            try:
                i = q.get_nowait()
            except queue.Empty:
                return
            _one(results, i)

    wall0 = time.time()
    threads = [threading.Thread(target=worker) for _ in range(a.concurrency)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.time() - wall0

    ok = [r for r in results if r and r["ok"]]
    if not ok:
        print("  ALL FAILED:", next((r for r in results if r), None))
        return 1
    ttfts = [r["ttft"] for r in ok if r["ttft"]]
    tps = [r["tok_s"] for r in ok]
    total_toks = sum(r["toks"] for r in ok)
    print(f"\n  ok                 {len(ok)}/{a.requests}")
    print(f"  TTFT               p50 {statistics.median(ttfts):.2f}s   max {max(ttfts):.2f}s")
    print(f"  per-stream tok/s   p50 {statistics.median(tps):.1f}")
    print(f"  AGGREGATE tok/s    {total_toks / wall:.1f}  across {a.concurrency} concurrent (wall {wall:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
