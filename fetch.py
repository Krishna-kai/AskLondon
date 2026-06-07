"""fetch.py - ensure source data is present so ingest runs end to end ON THE SPARK.

Reads sources.json (per-source: download URL + cached filename). With --fetch it
tries the URL into data/; on failure or without --fetch it uses the cached file.
Honest by design: it logs which path it used and never invents data. The real
DataPress / Fingertips / NOMIS download URLs get filled in sources.json when the
connector is rebuilt; today the cached CSVs in data/ are the truth.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

import config

_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sources.json")


def _sources() -> list[dict]:
    return json.load(open(_SRC)) if os.path.exists(_SRC) else []


def ensure(do_fetch: bool = False) -> list[str]:
    have: list[str] = []
    for s in _sources():
        dest = os.path.join(config.DATA_DIR, s["file"])
        if do_fetch and s.get("url"):
            try:
                print(f"  fetch {s['name']} <- {s['url']}")
                urllib.request.urlretrieve(s["url"], dest)
            except Exception as e:  # noqa: BLE001
                print(f"    fetch failed ({e}); falling back to cached")
        if os.path.exists(dest):
            have.append(s["name"])
            print(f"  ready: {s['name']} ({dest})")
        else:
            print(f"  MISSING: {s['name']} ({dest}) - fill url in sources.json on connector rebuild")
    return have


if __name__ == "__main__":
    ensure("--fetch" in sys.argv)
