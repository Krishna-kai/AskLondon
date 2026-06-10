"""sql_lane.py - the exact-numbers lane: a PydanticAI text-to-SQL agent over DuckDB.

The exact-computation lane. The
agent writes ONE read-only SQL SELECT over the `facts` table, runs it, self-corrects once
on error, and returns the figure plus the SQL as the citation. The number is computed by
DuckDB, never by the model. Use it for aggregates / thresholds that RAG + graph-rank cannot
do: averages, counts, totals, "how many boroughs above X", cross-borough maths.

Standalone:  python sql_lane.py "What is the average median taxpayer income across boroughs?"
As a tool:   agent.py exposes it as `compute_over_data`.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field

import duckdb
from pydantic_ai import Agent, RunContext
# NVIDIA NIM speaks the OpenAI-COMPATIBLE wire protocol (the de-facto standard that NIM,
# vLLM, Ollama, Together... all implement). PydanticAI's OpenAIChatModel / OpenAIProvider
# are just that transport - we point them at NVIDIA's endpoint running NEMOTRON, never at
# OpenAI. Aliased here so the code reads for what it actually is.
from pydantic_ai.models.openai import OpenAIChatModel as NemotronChatModel
from pydantic_ai.providers.openai import OpenAIProvider as NIMProvider

import config
import sql_db

SYSTEM = """You are Ask London's data analyst. Answer questions about London's 33 boroughs by
querying a DuckDB `facts` table with the run_sql tool.

run_sql is a REAL, working tool that executes SQL against a live DuckDB database and returns the
rows. You MUST call run_sql to get every number. Do NOT simulate, assume, guess, or describe what a
query "would" return, and never write placeholders like [YOUR FIGURE HERE] - if you have not called
run_sql and seen real rows, you do not have the answer.

Rules:
- Call run_sql to compute EVERY number. Never do arithmetic yourself and never invent a figure.
- Write ONE read-only SELECT per call. No INSERT/UPDATE/DELETE/DDL.
- Always filter by the relevant `indicator`. Ignore rows where value IS NULL for maths.
- If a query errors, read the error and retry once with a fix.
- Only AFTER run_sql returns real rows, give your final answer: state the figure (with units) and
  quote the exact SQL you ran as the citation. If the data cannot answer, say so plainly.

{schema}
"""

_agent: Agent | None = None


@dataclass
class _Deps:
    con: duckdb.DuckDBPyConnection
    executed: list = field(default_factory=list)   # SELECTs that actually ran (anti-fabrication guard)


COMPUTE_UNAVAILABLE = "compute unavailable: no SQL query was executed, so no figure was computed."
# DDL/write keywords forbidden even inside a SELECT (blocks stacked writes like "SELECT 1; DROP ...").
_FORBIDDEN = ("insert", "update", "delete", "drop", "create", "alter", "attach", "copy", "install", "load")
_EXTERNAL_READS = (
    "read_text", "read_blob", "read_csv", "read_json", "read_parquet",
    "glob", "parquet_scan", "sqlite_scan", "postgres_scan",
)


def sql_guard(sql: str) -> str | None:
    """Read-only safety gate for the SQL lane. Returns an ERROR string if the query is unsafe, or
    None for a single read-only SELECT/WITH. Pure and side-effect-free, so tests pin the guarantee."""
    stripped = sql.strip()
    low = stripped.rstrip(";").strip().lower()
    if not low.startswith(("select", "with")):
        return "ERROR: only read-only SELECT/WITH queries are allowed."
    if ";" in low:
        return "ERROR: only one SQL statement is allowed."
    if any(k in low for k in _FORBIDDEN):
        return "ERROR: query contains a forbidden write/DDL keyword."
    if any(f"{fn}(" in low for fn in _EXTERNAL_READS):
        return "ERROR: query cannot read external files or scan external sources."
    return None


def harden_connection(con: duckdb.DuckDBPyConnection) -> None:
    """Disable DuckDB file/network reads for model-generated SQL."""
    con.execute("SET enable_external_access=false")


def finalize_answer(executed: list, output: str) -> str:
    """Anti-fabrication guard: a figure only leaves the lane if a real SELECT actually ran. If
    nothing executed, the model's prose is ungrounded - refuse it. 'Never invent a number', in code."""
    return output if executed else COMPUTE_UNAVAILABLE


def _agent_for(schema: str) -> Agent:
    global _agent
    if _agent is not None:
        return _agent
    model = NemotronChatModel(
        config.SQL_NIM_MODEL,
        provider=NIMProvider(base_url=config.NIM_BASE_URL, api_key=config.NIM_API_KEY))
    agent = Agent(model, deps_type=_Deps, retries=2,
                  system_prompt=SYSTEM.format(schema=schema))

    @agent.tool
    def run_sql(ctx: RunContext[_Deps], sql: str) -> str:
        """Run one read-only DuckDB SELECT over `facts`; returns rows as JSON or an error string."""
        err = sql_guard(sql)
        if err:
            return err
        try:
            cur = ctx.deps.con.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = [list(map(lambda v: "" if v is None else str(v), r)) for r in cur.fetchmany(50)]
            ctx.deps.executed.append(sql)   # a real SELECT ran -> the figure is grounded
            return json.dumps({"columns": cols, "rows": rows})
        except Exception as e:  # noqa: BLE001 - surface for self-correction
            return f"ERROR: {type(e).__name__}: {e}"

    _agent = agent
    return agent


def answer(question: str) -> str:
    con = duckdb.connect(config.FACTS_DB, read_only=True)
    try:
        harden_connection(con)
        agent = _agent_for(sql_db.schema_text(config.FACTS_DB))
        deps = _Deps(con=con)
        out = agent.run_sync(question, deps=deps).output.strip()
        # Anti-fabrication guard (finalize_answer): refuse ungrounded prose if no SELECT ran.
        return finalize_answer(deps.executed, out)
    finally:
        con.close()


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is the average median taxpayer income across London boroughs?"
    print(config.banner())
    print(answer(q))
