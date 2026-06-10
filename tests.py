"""tests.py - pipeline acceptance tests + product-guarantee gates (the "test it" gate).

Runs in any mode; offline by default (EMBED_MODE=hash, LLM_MODE=test - no key, no GPU).
Used standalone and as a deploy step (deploy_spark.sh runs it after ingest, before the app).

Test strategy - two layers:
  1. PLUMBING (pipeline end to end): connector -> embeddings -> store + graph -> retrieval
     -> cited answer. Proves the data flows and the cited-answer contract holds.
  2. GUARANTEES (what the product promises - pinned so a refactor cannot silently break them):
       - read-only SQL safety  : sql_lane.sql_guard rejects writes/DDL, including stacked queries.
       - never-invent a number : sql_lane.finalize_answer refuses ungrounded prose (no SELECT -> no figure).
       - exact ranking         : graphstore.rank_by_indicator sorts real values (vector recall misses this).
       - exact compute         : sql_db builds the DuckDB facts table and aggregates correctly.

All gates run OFFLINE on the bundled data (no NIM key). The full two-lane agent on Nemotron
(live tool-calling + text-to-SQL) is exercised by doctor.py + a manual NIM-mode run; the code-level
guarantees above are pinned here so they hold regardless of which model serves.

  EMBED_MODE=hash STORE_MODE=local python tests.py
"""
from __future__ import annotations

import os
import sys

import config
import connector
import embeddings
import store as store_mod
from graphstore import GraphStore

_FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    mark = "PASS" if cond else "FAIL"
    line = f"  {mark}  {name}"
    if detail and not cond:
        line += f"  [{detail}]"
    print(line)
    if not cond:
        _FAILS.append(name)


def _ensure_index() -> None:
    if not (os.path.exists(config.STORE_PATH + ".json") and os.path.exists(config.GRAPH_PATH)):
        print("  (index missing -> running ingest first)")
        import ingest
        ingest.run(None)


def main() -> int:
    print(config.banner())

    # 1. connector
    facts = connector.load_fixtures(config.DATA_DIR)
    check("connector returns facts", len(facts) > 0, f"{len(facts)} facts")
    check("facts carry gss+value+source",
          all(f.get("gss") and f.get("value") and f.get("source") for f in facts[:25]))

    # 2. embeddings dimension
    qv = embeddings.embed(["life expectancy in Camden"], "query")
    check("embed dim matches config", qv.shape[1] == config.EMBED_DIM,
          f"{qv.shape[1]} vs {config.EMBED_DIM}")

    # 3. store + graph (built in-memory, independent of disk)
    st = store_mod.LocalStore(config.EMBED_DIM)
    g = GraphStore()
    texts = [f["text"] for f in facts]
    st.insert([f["id"] for f in facts], embeddings.embed(texts, "passage"), texts,
              [{"borough": f["borough"]} for f in facts])
    for f in facts:
        g.add_fact(f)
    check("store returns top-k", len(st.search(qv[0], 3)) == 3)
    check("graph has >=20 boroughs", len(g.boroughs()) >= 20, f"{len(g.boroughs())}")
    check("graph has MEASURED edges", any(e["rel"] == "MEASURED" for e in g.edges))

    # 4. retrieval over the saved index (ingest must have run)
    _ensure_index()
    import retrieval
    r = retrieval.retrieve("life expectancy in Camden", k=4)
    check("retrieval detects the borough via graph", "Camden" in r["boroughs"])
    check("retrieval returns cited evidence",
          bool(r["evidence"]) and all("sid" in e for e in r["evidence"]))

    # 5. answer contract
    import answer
    out = answer.ask("Is life expectancy higher for women than men in Camden?")
    check("answer returns sources", len(out["sources"]) > 0)
    check("answer is cited",
          ("[Source ID:" in out["answer"]) or config.LLM_MODE == "nim",
          "no [Source ID:] in test-mode draft")

    # 6. GUARANTEE - read-only SQL safety (the "never writes" promise)
    import sql_lane
    check("sql_guard allows SELECT", sql_lane.sql_guard("SELECT avg(value) FROM facts") is None)
    check("sql_guard allows WITH", sql_lane.sql_guard("WITH x AS (SELECT 1 v) SELECT * FROM x") is None)
    check("sql_guard blocks INSERT", sql_lane.sql_guard("INSERT INTO facts VALUES (1)") is not None)
    check("sql_guard blocks DROP", sql_lane.sql_guard("DROP TABLE facts") is not None)
    check("sql_guard blocks stacked write",
          sql_lane.sql_guard("SELECT 1; DROP TABLE facts") is not None,
          "a DROP stacked after a SELECT must be rejected")
    check("sql_guard blocks external file reads",
          sql_lane.sql_guard("SELECT * FROM read_text('README.md')") is not None)
    check("sql_guard blocks external globs",
          sql_lane.sql_guard("WITH x AS (SELECT * FROM glob('*.py')) SELECT count(*) FROM x") is not None)

    # 7. GUARANTEE - anti-fabrication: no figure escapes unless a real SELECT ran (never-invent, in code)
    check("guard refuses ungrounded prose",
          sql_lane.finalize_answer([], "the answer is 42") == sql_lane.COMPUTE_UNAVAILABLE)
    check("guard passes a grounded figure",
          sql_lane.finalize_answer(["SELECT ..."], "avg is 37,821") == "avg is 37,821")

    # 8. GUARANTEE - exact ranking: the graph sorts real values (what vector recall gets wrong)
    ranked = g.rank_by_indicator("expectancy", descending=True)
    asc = g.rank_by_indicator("expectancy", descending=False)
    check("graph ranking returns rows", len(ranked) > 0, f"{len(ranked)} rows")
    check("graph ranking sorted descending",
          all(ranked[i]["value"] >= ranked[i + 1]["value"] for i in range(len(ranked) - 1)))
    check("graph ranking high >= low", not asc or ranked[0]["value"] >= asc[0]["value"])

    # 9. GUARANTEE - exact compute: DuckDB facts table builds and aggregates (the SQL lane's substrate)
    import sql_db
    import tempfile
    import duckdb
    dbp = os.path.join(tempfile.mkdtemp(), "t.duckdb")
    nrows = sql_db.build_facts_db(facts, dbp)
    check("sql_db builds facts table", nrows > 0, f"{nrows} rows")
    con = duckdb.connect(dbp, read_only=True)
    sql_lane.harden_connection(con)
    try:
        con.execute("SELECT count(*) FROM read_text('README.md')").fetchone()
        external_blocked = False
    except duckdb.PermissionException:
        external_blocked = True
    boro = con.execute("SELECT count(DISTINCT borough) FROM facts WHERE value IS NOT NULL").fetchone()[0]
    con.close()
    check("DuckDB blocks external file access", external_blocked)
    check("sql_db aggregate computes", boro >= 20, f"{boro} boroughs with numeric values")

    n = len(_FAILS)
    print(f"\n{'ALL PASS' if not n else f'{n} FAILED: ' + ', '.join(_FAILS)}")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
