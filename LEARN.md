# Learn from Ask London

A guide for students and early-career builders. Ask London is a small, real, agentic AI app - about
2,400 lines of Python - and it was built to be read, not just run. This page shows you how to run it
on your own laptop today, what you can learn from the code, and where to look first.

## Run it in five minutes

It runs on **NVIDIA Nemotron** (served via NIM). The quickest way, on any laptop:

```bash
git clone https://github.com/Krishna-kai/AskLondon && cd AskLondon
./bootstrap.sh                                    # makes a venv, installs deps, builds an index
# get a free NVIDIA API key at build.nvidia.com, put NVIDIA_API_KEY=nvapi-... in .env, then:
.venv/bin/python -m streamlit run chat_app.py     # opens http://localhost:8501
```

That gives you the full two-lane agent on **cloud NIM** (validated on a Mac). The sovereign target is
the **NVIDIA DGX Spark**, where the whole stack runs locally - see `DEPLOY_SPARK.md`.

You can also run the tests with no key at all (a deterministic offline mode), which is a great way to
read what each guarantee protects:
```bash
EMBED_MODE=hash LLM_MODE=test .venv/bin/python tests.py     # 22 checks
```

> Footnote, not the headline: the wire protocol is OpenAI-compatible, so the same code can also point
> at a non-NVIDIA local model (Ollama / LM Studio / MLX). It is a portability fallback - the project
> is built for NVIDIA. See the README's portability footnote.

## What you can learn here

These are the principles the codebase is built on, in plain terms, with the file to read for each.

- **KISS - keep it simple.** Use the simplest thing that works: a numpy array for the vector store,
  a plain Python dictionary for the graph, `urllib` instead of a big framework. Proof: no file is over
  ~220 lines, and the agents are 80-180 lines each. Small files are easier to read and to trust.
- **DRY - do not repeat yourself.** There is one place to switch environments (`config.py`) and one
  "seam" for storage and one for embeddings, each with two backends behind it. The logic is written
  once. Read: `config.py`, `store.py`, `embeddings.py`.
- **YAGNI - you are not going to need it (yet).** Extra pieces (a heavier vector database, a reranker,
  a safety model) are wired up but switched off until they are actually needed. Build what the task
  needs now.
- **SOLID - five rules for clean structure.** Each file does one job. You add a new data source by
  writing one small adapter and listing it, without touching the core. Backends are swappable behind
  a shared interface. Read: `connector.py`, `store.py`.
- **DUNE - reuse before you rebuild.** The best code is the code you do not write because it already
  exists. We reused proven data parsers instead of writing new ones.

And two patterns worth stealing for any AI app you build:

- **Make the promise true in code, not just the prompt.** The app says it "never invents a number."
  That is not a hope written into a prompt; it is a function. The compute lane returns "compute
  unavailable" unless a real SQL query actually ran. Read: `sql_lane.py` (`sql_guard`, `finalize_answer`).
- **Test the promises, not just the plumbing.** `tests.py` checks the pipeline AND the guarantees:
  that the SQL lane refuses to write, that it never invents a figure, that rankings are exact. If a
  future change breaks a promise, a test fails.

## A reading order for the code

1. `config.py` - how one codebase runs on a laptop, a local model, or a server, by config alone.
2. `agent.py` - the brain: a tool-calling loop that picks between two "lanes" and writes a cited answer.
3. `retrieval.py` + `graphstore.py` - lane A: search plus a small graph that gets rankings exactly right.
4. `sql_lane.py` - lane B: an agent that writes SQL to compute exact numbers, with the safety guards.
5. `tests.py` - the 22 checks, and what each one protects.

## The bigger idea: a second brain you build with the agent

This whole project was built inside a "second brain" - a folder of plain-text notes that an AI coding
agent reads, writes, and keeps consistent, governed by a `CLAUDE.md` that tells it the rules. That is
Andrej Karpathy's "LLM Wiki" pattern, and it is a skill worth learning early: you stay in charge of
sourcing and judgement, the agent does the grunt work, and a "lint" step keeps everything honest.

## Why it is built this way

The tool is not the point. Better information gives people more choices, and the deciding stays human.
The aim of sharing the code is simple: hand the next builders something they can take apart, learn
from, and carry into their own work. By their fruits.
