# Ask London - Architecture, Flow & Intent

> How Ask London works: the intent, the high-level architecture, the request flow, and the
> two-lane agent. Grounded in the code.

---

## 1. Intent: a mosaic view of London's data, every tile sourced

**The problem.** London's truth is public but fragmented - scattered across ~1,300 GLA / ONS /
OHID datasets, each its own spreadsheet. Stitching a borough's *income* to its *health* to its
*affordability* is half a day of manual spreadsheet work, so almost nobody does it.

**The intent.** Ask London assembles a **mosaic**: it pulls the relevant tiles (income, housing,
deprivation, health...) for the borough(s) in question and composes them into **one answer, in
seconds**. And every tile is **referred back to its source content** - each figure carries a
`[Source ID: N]` that points to the exact fact chunk, its dataset and period. The user gets a
composite picture *and* a way to verify and dig into the underlying content.

> One line: **"Ask London does the stitching."** It turns fragmented open data into a single
> cited, cross-source view, and points you to the source for every number.

Two properties make the mosaic trustworthy:
- **Cross-source by design** - the join across datasets (the "tiles") is a first-class feature, not
  a prompt trick (see the graph in Section 2).
- **Never invents a number** - every figure is computed from data and cited; if the data cannot
  answer, the agent says so plainly.

---

## 2. High-level architecture (one screen)

```
   ┌──────────────────────────────────────────────────────────────────┐
   │  UI            Streamlit chat (chat_app.py) - text + voice         │
   ├──────────────────────────────────────────────────────────────────┤
   │  AGENT         agent.py - Nemotron tool-calling loop               │
   │                decides to search, then writes a CITED answer       │
   ├──────────────────────────────────────────────────────────────────┤
   │  RETRIEVAL     retrieval.py - assembles the mosaic of evidence:    │
   │                 • vector search  (semantic, NVIDIA embeddings)     │
   │                 • graph join     (cross-source facts per borough)  │
   │                 • graph rank     (exact "highest / lowest" answers)│
   ├──────────────────────────────────────────────────────────────────┤
   │  DATA          store.py  - fact chunks + their vectors            │
   │                graphstore.py - borough/indicator/source graph      │
   │                connector.py + economy.py - live ingest from        │
   │                  London Datastore / OHID (bundled parsers)         │
   ├──────────────────────────────────────────────────────────────────┤
   │  MODELS        NVIDIA Nemotron (reasoning) + NeMo Retriever        │
   │                embeddings - cloud today, local on a DGX Spark      │
   └──────────────────────────────────────────────────────────────────┘
   Config-swappable (EMBED_MODE / STORE_MODE / LLM_MODE / NIM_BASE_URL):
   laptop+cloud-NIM today  ->  fully local on the Spark with one env change.
```

**The five data tiles today**: taxpayer income (HMRC), housing affordability (house-price-to-earnings),
deprivation (IMD 2019), employment rate (ONS Nomis), life expectancy (OHID). 202 cited fact chunks,
a 5-source / 9-indicator graph.

---

## 3. The flow (a question's journey, end to end)

```
1. ASK        user types or speaks a question ("least affordable borough?")        chat_app.py
2. DECIDE     the agent grounds first (always retrieves), then may issue more       agent.py
              targeted searches - e.g. one per borough for a comparison
3. RETRIEVE   retrieval assembles the evidence mosaic:                              retrieval.py
                ranking? -> sort the graph's exact values (the correct answer)
                vector   -> NVIDIA embedding -> nearest fact chunks
                borough? -> graph join -> that borough's facts across ALL sources
4. CITE       each kept fact is numbered [Source ID: N] with its value+period       retrieval.py
5. ANSWER     Nemotron writes the answer using ONLY the numbered evidence,          agent.py
              citing every figure; refuses if the evidence can't answer
6. SHOW       the cited answer + a Sources panel (the "refer to content")           chat_app.py
              + spoken reply when the ElevenLabs key is set
```

Why two retrieval modes plus ranking: vector finds *relevant passages*, the graph supplies
*connected facts across sources* (the mosaic) and *exact orderings* (vector recall alone gets
"richest borough" wrong; the graph sorts the real values and gets it right).

---

## 4. The agent - two lanes (RAG + PydanticAI SQL)

The shipped agent (`agent.py`) is a **Nemotron tool-calling agent with two lanes**; the model picks
the lane and can mix them in one answer.

### Lane A - retrieval (RAG + graph): tool `search_london`
- Raw OpenAI-compatible tool-calling on Nemotron, gather-then-synthesize: the model calls
  `search_london` (several times for a comparison; a grounding floor always retrieves once), then a
  "thinking-off" turn writes the cited answer.
- `search_london` returns the retrieval mosaic - vector search + graph cross-source join + exact
  graph ranking - as numbered `[Source ID]` evidence. Best for cited facts, comparisons, rankings.

### Lane B - exact computation (PydanticAI text-to-SQL): tool `compute_over_data`
- **Wired in** as `sql_lane.py`: a **PydanticAI** `Agent` over a DuckDB `facts` table, pointed at the
  same Nemotron endpoint (PydanticAI's OpenAI-compatible model class is just the wire protocol, not
  OpenAI). It writes one read-only SQL `SELECT`, runs it,
  **self-corrects once** on error, and returns the figure **plus the SQL** as the citation - the
  number computed by DuckDB, never the model.
- Best for aggregates RAG cannot do: averages, counts, totals, thresholds ("how many boroughs above
  £40k", "average median income", "richest minus poorest").
- The main agent calls it as a tool, so one question can both retrieve cited facts and compute an
  aggregate, and the final answer cites both lanes.

**SQL lane model knob (`SQL_NIM_MODEL`)**

The SQL lane gets its own model env var, separate from `NIM_MODEL`. This matters because
**Nemotron Super 49B malforms the SQL tool-call JSON** - it passes empty `args={}` on every
`run_sql` call, the tool never fires, and the model then fabricates a figure ("I've simulated
the output"). **Nano-9B-v2 tool-calls cleanly** - validated on cloud NIM 2026-06-06.
`SQL_NIM_MODEL` defaults to `NIM_MODEL`, so a single-model setup needs no change; set it
explicitly to pin the SQL lane to Nano when the main agent uses a bigger model.

**Anti-fabrication guard**

The "never invents a number" promise is enforced in code, not just by the system prompt.
`sql_lane._Deps.executed` tracks every SQL `SELECT` that actually ran. If `answer()` completes
without a real query executing - because the model ignored the tool, or the tool errored on
every retry - it returns `"compute unavailable: no SQL query was executed"` rather than
forwarding the model's prose. A figure only leaves the SQL lane when DuckDB computed it.

### How to answer "Do you use PydanticAI?"
> "Yes - the agent has two lanes. The retrieval lane is a lean Nemotron tool-calling RAG agent over a
> civic entity graph; the computation lane is a **PydanticAI text-to-SQL agent** (`sql_lane.py`) that
> runs SQL over a DuckDB facts table for exact aggregates and quotes the SQL as its citation. The
> model picks the lane, and both run on the same Nemotron endpoint - local on the Spark."

Why two lanes: the graph gets specific facts and rankings exactly right; the SQL lane handles
open-ended arithmetic. Every figure, from either lane, is cited - the graph to its source chunk, the
SQL to its query.

---

## 5. Why these choices (one line each)

- **Cited, never-invent** - trust is the product; a civic tool that hallucinates a number is worse
  than useless. Every figure traces to source content, and the anti-fabrication guard enforces
  this in code: the SQL lane returns "compute unavailable" rather than a model-generated figure.
- **A graph, not just vectors** - the mosaic (cross-source join) and exact ranking are graph
  operations; vectors alone can't do them reliably.
- **Nemotron + local-on-Spark** - open models, sovereign deployment; the data and reasoning stay on
  the box, only the voice transits ElevenLabs.
- **Config-swappable** - the exact same agent runs on a laptop (cloud NIM) and on the Spark (local
  Nemotron) by changing env vars, not code. Including `SQL_NIM_MODEL`: pin the compute lane to
  a reliable tool-calling model independently of the main reasoning model.
- **Reuse over rebuild** - the connector reuses proven London Datastore parsers (bundled in `vendor/`);
  nothing re-invented.

---

## 6. FAQ

- **"Is it agentic?"** Yes - the model decides when and how many times to search (e.g. multiple
  searches for a cross-borough comparison), then synthesizes. Tool-calling loop on Nemotron.
- **"Does it hallucinate numbers?"** No - at two levels. The retrieval lane answers only from
  retrieved, numbered evidence and refuses when data is absent. The SQL lane has a code-level
  anti-fabrication guard: if no `SELECT` actually executed, `answer()` returns
  `"compute unavailable"` rather than forwarding model prose. Both guards are pinned by `tests.py`
  (22 checks). Validated on cloud NIM (first 2026-06-06, re-run 2026-06-07 after the SQL-lane refactor):
  the SQL lane returned the real average (£37,821) and the correct borough count (13 above average),
  both with the SQL query as citation.
- **"How does it get exact rankings right?"** The graph stores the real values; a "highest/lowest"
  question sorts them deterministically rather than trusting vector recall.
- **"What's the data?"** Real London open data - HMRC income, house-price-to-earnings affordability,
  IMD 2019 deprivation, OHID life expectancy - fetched live from the London Datastore / OHID.
- **"Where does NVIDIA fit?"** Nemotron does the reasoning; NeMo Retriever embeddings power
  retrieval; designed to run entirely on a DGX Spark.
- **"Is it just RAG?"** It's RAG + a civic entity graph (cross-source join + exact ranking) + a
  cited-answer contract. The graph is what makes the mosaic and the rankings correct.

---

## 7. One-liner

> A voice-enabled chat agent on NVIDIA Nemotron that assembles a **cited mosaic** of London's
> fragmented open data - income, housing, deprivation, health - per borough, gets the numbers and
> rankings exactly right from a civic entity graph, never invents a figure, and runs fully local on
> a DGX Spark.
