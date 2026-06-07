# Ask London - NVIDIA Hack for Impact (London)

**Challenge track: Economic Systems** · **Foundation: City of London open data** ·
**Models: NVIDIA Nemotron + NeMo Retriever, served on NIM · ElevenLabs voice**

> Ask the question. Get one cited answer across five London datasets. Every number traced to its
> source. Never invented. Built to run on one NVIDIA DGX Spark.
>
> **A greenfield project** - a clean, self-contained repo built for this brief and taken greenfield
> to deployed: from an empty directory to a tested, cited, two-lane agent on NVIDIA Nemotron.

---

## The problem

London keeps the truth about itself in public, but scattered. Income sits in one HMRC table.
House prices in another. Employment at the ONS. Health at OHID. Deprivation in the IMD. To answer
one honest question - "where do people earn the least but pay the most to live?" - you'd open five
datasets and lose an afternoon. So almost nobody does.

## What Ask London does

You ask a question - you can speak it - and it pulls the right facts across all five sources, joins
them per borough, and hands back one cited answer in seconds. Every number points to where it came
from. And it never makes a number up. We mean that in code, not just in the prompt.

## How it works - two lanes, one Nemotron

The model picks the lane, and can use both in one answer.

**The retrieval lane (RAG + a civic graph).** It embeds your question with NVIDIA NeMo Retriever,
finds the matching facts, then walks a borough/indicator/source graph to join them across datasets.
"Highest / lowest" questions get sorted on the graph's real stored values, so the ranking is right -
vector search alone gets "richest borough" wrong. Every fact comes back numbered, `[Source ID: N]`.

**The compute lane (PydanticAI text-to-SQL).** For sums RAG can't do - averages, counts, "how many
boroughs above X" - it writes one read-only SQL `SELECT` over a DuckDB table, runs it, and quotes
the SQL back as the citation. DuckDB computes the number. The model never does. And if no query
actually ran, the lane returns "compute unavailable" instead of guessing. That's the never-invent
rule, enforced in code - not a prompt we hope holds.

One finding shaped this: Nemotron-Nano-9B-v2 tool-calls cleanly, while bigger reasoning models
malformed the SQL tool-call JSON and then made a number up. So the compute lane is pinned to Nano by
its own config knob (`SQL_NIM_MODEL`), independent of the main model.

```
ASK ──► DECIDE (which lane) ──► RETRIEVE  ┌─ vector search  (NeMo Retriever embeddings)
                                          ├─ graph join     (cross-source facts per borough)
                                          ├─ graph rank     (exact "highest / lowest")
                                          └─ SQL compute    (DuckDB exact aggregates)
        ──► CITE every number ──► ANSWER (Nemotron, cited) ──► SPEAK (ElevenLabs)
```

## The NVIDIA stack - all on one box

`nim_stack.sh` brings up four NVIDIA NIM containers side by side on the Spark:

| Container | Port | Model |
|---|---|---|
| LLM | 8000 | Nemotron-Nano-9B-v2 (reasoning + tool-calling + text-to-SQL) |
| Embeddings | 8001 | NeMo Retriever (`llama-3.2-nv-embedqa-1b-v2`) |
| Reranker | 8002 | `llama-nemotron-rerank-1b-v2` |
| Safety guard | 8003 | `llama-3.1-nemotron-safety-guard-8b-v3` |

The full Nemotron stack - reason, retrieve, rerank, and safety - runs co-resident, roughly 42 GB of
the GB10's 128 GB unified memory. The data and the reasoning stay in the room. Most teams use the
clever model for one job: talking. We use Nemotron for two - the thinking and the finding - locally,
with the trust built in. That's the honest best-use.

## Voice (ElevenLabs)

Speech-in with Scribe v2, speech-out with Monolingual v1. Four British voices matched to who's
asking - Charlie for the citizen, Daniel for the analyst, James for the CFO, Thomas for the
public-health lead. Before any answer is spoken, a clean-up pass strips the `[Source ID]` tags and
the markdown, so the voice reads like a person, not a screen reader reading formatting. The whole
voice layer switches on from one key in `.env`; pull the key and it drops back to text, no code
change. Voice makes a civic tool usable by people who'd never open a spreadsheet - which is the point.

## The data - real London open data, fetched live

| Source | Indicator | Provider |
|---|---|---|
| HMRC | Taxpayer income | London Datastore |
| House-price-to-earnings | Housing affordability | London Datastore |
| IMD 2019 | Deprivation | London Datastore |
| ONS Annual Population Survey | Employment rate | Nomis API |
| OHID Fingertips | Life expectancy | OHID |

202 cited fact chunks across the 33 boroughs, 5 sources. A civic entity graph
(borough / indicator / source) plus a DuckDB facts table, both built at ingest on the box.

## Why Economic Systems

Four of our five datasets are economic - income, housing affordability, employment, deprivation -
and the questions we answer are economic decisions: where costs are highest, where incomes are
lowest, where the affordability gap is widest, how many boroughs sit below a line. The health and
deprivation data keeps those numbers honest, grounded in lived inequality rather than headlines.

## Run it (greenfield to deployed)

The same code runs on a laptop against cloud NIM and on the Spark against local NIM - the move is a
`.env` change, not a code change. Full greenfield guide: [`DEPLOY_SPARK.md`](DEPLOY_SPARK.md).

```bash
./bootstrap.sh          # venv + deps + offline index (no key needed)
./nim_stack.sh up       # on the Spark: four NIM containers, ports 8000-8003
./deploy_spark.sh       # wait for model -> ingest live data -> tests -> chat app on :8501
```

Architecture detail: [`ARCHITECTURE.md`](ARCHITECTURE.md) · readiness review:
[`HACKATHON_READINESS.md`](HACKATHON_READINESS.md).

## Honest status

Validated end to end on **cloud NIM**: both lanes correct, citations holding, the compute lane
returning real figures (£37,821 average median income, 13 boroughs above it, each with its SQL as
proof). The one thing left is running it on the **Spark itself** - the bring-up is scripted and
ready; the box is the final step. We'd rather say that plainly than claim a box run we haven't done.

## Team

Built by **[@Krishna-kai](https://github.com/Krishna-kai)** with
[@ml-mahendra](https://github.com/ml-mahendra), [@mkmdp2020](https://github.com/mkmdp2020), and
[@ShPrak](https://github.com/ShPrak) (on-call technical support for P0 blockers).

Built on [PydanticAI](https://ai.pydantic.dev), [DuckDB](https://duckdb.org), NVIDIA NIM +
NeMo Retriever, ElevenLabs, and open data from the London Datastore, ONS Nomis, and OHID Fingertips.
