"""graphstore.py - the civic entity graph (the GraphRAG layer).

Built FROM the same fact chunks at ingest (not loaded from graph.json - that is the
code-map). Models the structure that makes Ask London's cross-source join a
first-class capability instead of a prompt trick:

  nodes:  borough (gss, name) | indicator | source
  edges:  (borough) -MEASURED {value, period, source}-> (indicator)
          (indicator) -SOURCED_FROM-> (source)

This is the project's own E6 relationship taxonomy (MEASURED_IN / SOURCED_FROM /
COMPARED_TO). connected_facts() is the traversal: given the boroughs/indicators in
a question, return the connected, cited facts across ALL sources for those
boroughs - exactly the "jobs vs deprivation for the same borough" move.

Pure-python dict graph (no networkx needed). On the Spark, the same edges load into
cuGraph for GPU traversal; this is the portable fallback.
"""
from __future__ import annotations

import json
import os


class GraphStore:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []

    def _node(self, nid: str, ntype: str, label: str, **attrs) -> str:
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, "type": ntype, "label": label, **attrs}
        return nid

    def add_fact(self, f: dict) -> None:
        b = self._node(f"borough:{f['gss']}", "borough", f["borough"], gss=f["gss"])
        ind = self._node(f"indicator:{f['indicator']}", "indicator", f["indicator_label"])
        src = self._node(f"source:{f['source']}", "source", f.get("source_title", f["source"]))
        self.edges.append({
            "src": b, "rel": "MEASURED", "dst": ind, "value": f["value"],
            "period": f.get("period", ""), "unit": f.get("unit", ""),
            "source": f["source"], "text": f["text"], "fact_id": f["id"],
        })
        self.edges.append({"src": ind, "rel": "SOURCED_FROM", "dst": src})

    # ── lookups ──
    def boroughs(self) -> list[dict]:
        return [n for n in self.nodes.values() if n["type"] == "borough"]

    def indicators(self) -> list[dict]:
        return [n for n in self.nodes.values() if n["type"] == "indicator"]

    def _borough_match(self, edge: dict, needle: str) -> bool:
        n = self.nodes[edge["src"]]
        return (needle.lower() in n["label"].lower()
                or needle.lower() == n.get("gss", "").lower())

    def connected_facts(self, boroughs: list[str] | None = None,
                        indicators: list[str] | None = None, limit: int = 12) -> list[dict]:
        """Traversal: MEASURED edges filtered by borough and/or indicator hints.
        Returns cited evidence rows (one per measurement), the cross-source join."""
        out = []
        for e in self.edges:
            if e["rel"] != "MEASURED":
                continue
            if boroughs and not any(self._borough_match(e, b) for b in boroughs):
                continue
            if indicators:
                hay = (e["dst"] + " " + self.nodes[e["dst"]]["label"]).lower()
                if not any(i.lower() in hay for i in indicators):
                    continue
            out.append({
                "borough": self.nodes[e["src"]]["label"],
                "indicator": self.nodes[e["dst"]]["label"],
                "value": e["value"], "period": e["period"], "unit": e["unit"],
                "source": e["source"], "content": e["text"], "fact_id": e["fact_id"],
            })
            if len(out) >= limit:
                break
        return out

    def rank_by_indicator(self, hint: str | None, descending: bool = True,
                          n: int = 8) -> list[dict]:
        """Exact ranking from the graph: MEASURED edges with numeric values, filtered
        by an indicator hint (e.g. 'income'), sorted by value. This is the deterministic,
        correct answer to 'which borough has the highest/lowest X' that vector recall misses."""
        rows = []
        for e in self.edges:
            if e["rel"] != "MEASURED" or not e.get("value"):
                continue
            label = (self.nodes[e["dst"]]["label"] + " " + e["dst"]).lower()
            if hint and hint not in label:
                continue
            try:
                v = float(str(e["value"]).replace(",", ""))
            except ValueError:
                continue
            rows.append({"borough": self.nodes[e["src"]]["label"], "value": v,
                         "indicator": self.nodes[e["dst"]]["label"], "content": e["text"]})
        rows.sort(key=lambda r: r["value"], reverse=descending)
        return rows[:n]

    def stats(self) -> dict:
        from collections import Counter
        nt = Counter(n["type"] for n in self.nodes.values())
        et = Counter(e["rel"] for e in self.edges)
        return {"nodes": len(self.nodes), "edges": len(self.edges),
                "node_types": dict(nt), "edge_types": dict(et)}

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        json.dump({"nodes": list(self.nodes.values()), "edges": self.edges},
                  open(path, "w"), indent=0)

    @classmethod
    def load(cls, path: str) -> "GraphStore":
        d = json.load(open(path))
        g = cls()
        g.nodes = {n["id"]: n for n in d["nodes"]}
        g.edges = d["edges"]
        return g
