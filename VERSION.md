# Ask London - Versions

## v0.4 - voice, employment data, pre-public hardening (current)

- **Voice chat** (`chat_app.py`, `voice.py`): speak the question, hear the answer. Four British
  voices matched to the persona (citizen / analyst / CFO / health) via ElevenLabs Scribe v2 (STT)
  + Monolingual v1 (TTS); a clean-up pass strips citations and markdown before speech. One-key switch-on.
- **Employment data** (`economy.py`): borough employment rate from the ONS Annual Population Survey
  via the Nomis API. The dataset is now **5 sources / 202 cited chunks** (income, housing, deprivation,
  employment, health); a fresh ingest builds a 9-indicator / 5-source civic graph.
- **Pre-public hardening**: MIT `LICENSE` added; internal box hostnames genericized; test strategy
  expanded to **22 checks** that pin the product guarantees (read-only SQL safety, never-invent,
  exact ranking, exact compute) on top of the pipeline plumbing - all offline, no key. Docs pass the
  quality suite (publish-grade).

## v0.3 - SQL lane hardening + cloud NIM validation

Shipped on the two-lane agent: the compute lane is now reliable and its "never invents a number"
promise is enforced in code.

- **`SQL_NIM_MODEL` knob**: the SQL lane gets its own model env var, separate from `NIM_MODEL`.
  Critical finding: Nemotron Super 49B malforms SQL tool-call JSON (passes empty `args={}` on
  every `run_sql` call, then fabricates a figure). Nano-9B-v2 tool-calls cleanly. Locking the
  compute lane to Nano regardless of the main agent's model is now one env var.
- **Anti-fabrication guard**: `sql_lane._Deps.executed` tracks real SELECTs. `answer()` returns
  `"compute unavailable"` if no query executed - the SQL lane never forwards model prose as a
  figure. The "never invents a number" contract is code-enforced, not just prompt-enforced.
- **Cloud NIM validated end-to-end** (2026-06-06): RAG + graph + SQL lane all correct on cloud
  NIM. SQL lane returned £37,821 avg median income and 13 boroughs above average, with SQL
  query as citation. Validated model everywhere: `nvidia/nvidia-nemotron-nano-9b-v2`.
- **DEPLOY_SPARK.md**: rewritten as a complete greenfield guide - inventory -> docker login ->
  `nim_stack.sh up` -> `bootstrap.sh` -> configure `.env` -> `deploy_spark.sh`.

## v0.2 - chat UI + two-lane agent
A ChatGPT-style chat over the Ask London agent, on NVIDIA Nemotron.

- **Chat UI** (`chat_app.py`): conversation screen - message bubbles, history, a chat box at the
  bottom, dark theme, a sidebar voice recorder. Same agent underneath; front-end only.
- **Two-lane agent** (`agent.py`):
  - **Retrieval** (`search_london`) - RAG + civic graph: cited facts, cross-source joins, exact rankings.
  - **Computation** (`compute_over_data`) - a PydanticAI text-to-SQL agent (`sql_lane.py`) over a
    DuckDB facts table for exact aggregates, quoting the SQL as its citation.
- **Data**: income (HMRC), housing affordability, deprivation (IMD 2019), life expectancy (OHID) -
  ~170 cited fact chunks across 4 sources at v0.2 (now 202 / 5 sources, see v0.4), plus a SQL facts table.
- **Voice**: ElevenLabs STT/TTS seam (`voice.py`), live when the key is set.
- **Deploy**: `serve_model.sh` + `deploy_spark.sh` + `doctor.py` + `tests.py` - ingest + serve +
  app, designed to run fully local on an NVIDIA DGX Spark.

## v0.1 - first end-to-end agent
Single question/answer Streamlit form (`app.py`) over the retrieval agent. Preserved for
reference; the chat UI supersedes it.

## Next
Deliberately minimal for now; clean adds:
- token-by-token streaming in the chat,
- multi-turn follow-up memory ("what about its deprivation?"),
- more open-data sources (jobs, crime, air quality) via the adapter pattern.

The agent + retrieval + graph + SQL backend carry forward across UI changes.
