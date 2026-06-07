"""sql_db.py - build the DuckDB `facts` table from the ingested facts.

The SQL lane (sql_lane.py) computes EXACT aggregates over this table - averages,
counts, totals, thresholds, cross-borough maths - the open-ended numeric questions
that vector RAG and graph-rank cannot answer. One row per (borough, indicator, period).
"""
from __future__ import annotations

import os

import duckdb


def build_facts_db(facts: list[dict], path: str) -> int:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    con = duckdb.connect(path)
    con.execute("""CREATE TABLE facts (
        gss VARCHAR, borough VARCHAR, indicator VARCHAR, indicator_label VARCHAR,
        value DOUBLE, period VARCHAR, unit VARCHAR, source VARCHAR)""")
    rows = []
    for f in facts:
        gss = (f.get("gss") or "")
        if gss.startswith("E09-ALL") or gss == "ALL":   # skip league/ranking pseudo-rows
            continue
        raw = str(f.get("value") or "").replace(",", "").strip()
        try:
            val = float(raw) if raw else None
        except ValueError:
            val = None
        rows.append((gss, f.get("borough"), f.get("indicator"), f.get("indicator_label"),
                     val, f.get("period"), f.get("unit"), f.get("source")))
    con.executemany("INSERT INTO facts VALUES (?,?,?,?,?,?,?,?)", rows)
    con.close()
    return len(rows)


def schema_text(path: str) -> str:
    """Compact schema + the indicators actually present, for the SQL agent's prompt."""
    con = duckdb.connect(path, read_only=True)
    inds = con.execute(
        "SELECT indicator, any_value(indicator_label), any_value(unit), "
        "count(*), count(value) FROM facts GROUP BY indicator ORDER BY indicator").fetchall()
    con.close()
    lines = [
        "TABLE facts  (one row per borough x indicator x period; 33 London boroughs)",
        "  columns: gss, borough, indicator, indicator_label, value (DOUBLE, NULL if non-numeric), period, unit, source",
        "  indicators present (indicator -> label [unit], rows with a numeric value):",
    ]
    for ind, label, unit, n, nv in inds:
        lines.append(f"    {ind} -> {label} [{unit}]  ({nv} numeric)")
    lines.append("  Always filter by indicator. Use TRY_CAST only if needed; value is already DOUBLE.")
    return "\n".join(lines)
