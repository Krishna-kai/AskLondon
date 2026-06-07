"""agent.py - the Ask London agent.

A tool-calling loop on Nemotron: the model decides when to search London open data,
and can search more than once (one query per topic) for a cross-source question, then
a clean thinking-off synthesis turn writes the cited answer. This is the proven
m4l_core.py shape, over the NVIDIA-native store + graph (retrieval.py).

  LLM_MODE=nim  -> the real agent on Nemotron (cloud today, local Spark on Day 0)
  LLM_MODE=test -> deterministic fallback (assemble retrieved evidence), no key needed

Why two phases: Nemotron is a reasoning model - in the gather phase it reasons and
emits tool_calls (content empty, that is expected); the final synthesis runs with
thinking off so the answer text is populated and directly cited. Both verified live.
"""
from __future__ import annotations

import json
import urllib.request

import config
import retrieval
from answer import PERSONAS

SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_london",
        "description": ("Search London open data (income, housing, deprivation, health) for "
                        "cited facts about specific boroughs. Call once per distinct topic; for a "
                        "comparison across topics or boroughs, call multiple times."),
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string",
                      "description": "a focused topic + borough, e.g. 'life expectancy Camden'"}},
            "required": ["query"]},
    },
}

# Lane B: exact computation over the data via SQL (PydanticAI text-to-SQL, sql_lane.py).
COMPUTE_TOOL = {
    "type": "function",
    "function": {
        "name": "compute_over_data",
        "description": ("Compute an EXACT number or aggregate across boroughs via SQL: averages, "
                        "counts, totals, thresholds, cross-borough maths (e.g. 'average income', "
                        "'how many boroughs above X', 'difference between richest and poorest'). "
                        "Returns the figure plus the SQL. Use this, not search, for any calculation."),
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string", "description": "the numeric question to compute"}},
            "required": ["question"]},
    },
}


def _chat(messages, tools=None, max_tokens=1024, thinking=None):
    body = {"model": config.NIM_MODEL, "messages": messages,
            "max_tokens": max_tokens, "temperature": 0}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    if thinking is not None:
        body["chat_template_kwargs"] = {"enable_thinking": thinking}
    req = urllib.request.Request(config.NIM_BASE_URL + "/chat/completions",
                                 data=json.dumps(body).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {config.NIM_API_KEY}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)["choices"][0]["message"]


def _search(query: str, pool: list[dict]) -> list[dict]:
    """Run retrieval; append unique evidence to the shared pool with stable source ids."""
    seen = {p["content"] for p in pool}
    added = []
    for e in retrieval.retrieve(query, k=5)["evidence"]:
        if e["content"] in seen:
            continue
        e = dict(e, sid=len(pool) + 1)
        pool.append(e)
        added.append(e)
    return added


def _compute(subq: str, pool: list[dict]) -> str:
    """Lane B: run the PydanticAI text-to-SQL agent and fold its result into the pool."""
    try:
        import sql_lane
        result = sql_lane.answer(subq)
    except Exception as e:  # noqa: BLE001 - SQL lane is best-effort
        return f"compute unavailable: {e}"
    pool.append({"content": f"Computed over the data ({subq}): {result}",
                 "via": "sql", "sid": len(pool) + 1})
    return result


def _synthesize(question: str, persona: str, pool: list[dict]) -> str:
    top = pool[:12]   # cap context: enough to answer, avoids token pressure
    ctx = "\n".join(f"[Source ID: {e['sid']}] {e['content']}" for e in top) or "(no evidence)"
    sys = (f"You are Ask London, answering for {PERSONAS.get(persona, PERSONAS['citizen'])}. "
           "Answer ONLY from the numbered sources. Cite every figure as [Source ID: N] with "
           "the exact value, borough and period. If the sources do not answer, say so plainly.")
    msgs = [{"role": "system", "content": sys},
            {"role": "user", "content": f"Question: {question}\n\nSources:\n{ctx}"}]
    # Nemotron sometimes spends its whole budget on reasoning and returns empty content.
    # Try thinking-off, then thinking-on with more room, then a deterministic cited draft.
    for opts in ({"max_tokens": 1024, "thinking": False}, {"max_tokens": 1600, "thinking": None}):
        try:
            text = (_chat(msgs, **opts).get("content") or "").strip()
            if text:
                return text
        except Exception:  # noqa: BLE001
            pass
    return "Based on the cited London open data:\n" + "\n".join(
        f"- {e['content']} [Source ID: {e['sid']}]" for e in top[:4])


def ask(question: str, persona: str = "citizen", max_steps: int = 3) -> dict:
    if config.LLM_MODE != "nim" or not config.NIM_API_KEY:
        import answer   # deterministic fallback (no key)
        return {**answer.ask(question, persona), "trace": [{"query": question, "hits": "test-mode"}]}

    sys = (f"You are Ask London, answering for {PERSONAS.get(persona, PERSONAS['citizen'])}. "
           "Two tools: search_london (retrieve cited facts about specific boroughs - call it "
           "separately per borough/topic) and compute_over_data (compute exact aggregates: "
           "averages, counts, totals, thresholds, cross-borough maths, via SQL). Use "
           "compute_over_data for ANY calculation. Never invent numbers; answer only from tool results.")
    messages = [{"role": "system", "content": sys},
                {"role": "user", "content": question}]
    pool: list[dict] = []
    trace: list[dict] = []

    # Grounding floor: always retrieve once on the raw question (this also lets a
    # multi-borough question hit the graph join), then let the agent add searches/compute.
    seeded = _search(question, pool)
    trace.append({"query": question, "hits": len(seeded)})

    for _ in range(max_steps):
        msg = _chat(messages, tools=[SEARCH_TOOL, COMPUTE_TOOL], max_tokens=1024)
        calls = msg.get("tool_calls") or []
        if not calls:
            break
        messages.append({"role": "assistant", "content": msg.get("content") or "",
                         "tool_calls": [{"id": c["id"], "type": "function",
                                         "function": c["function"]} for c in calls]})
        for c in calls:
            name = c["function"].get("name")
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except Exception:  # noqa: BLE001
                args = {}
            if name == "compute_over_data":
                subq = args.get("question", question)
                trace.append({"compute": subq})
                messages.append({"role": "tool", "tool_call_id": c["id"],
                                 "content": _compute(subq, pool)})
            else:
                q = args.get("query", question)
                added = _search(q, pool)
                trace.append({"query": q, "hits": len(added)})
                messages.append({"role": "tool", "tool_call_id": c["id"],
                                 "content": json.dumps([{"source_id": e["sid"], "content": e["content"]}
                                                        for e in added])})

    answer_text = _synthesize(question, persona, pool)
    return {"question": question, "persona": persona, "answer": answer_text,
            "sources": [{"sid": e["sid"], "via": e.get("via", "vector"), "content": e["content"]}
                        for e in pool],
            "trace": trace}


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Is life expectancy higher for women than men in Camden?"
    print(config.banner())
    out = ask(q)
    print("\nTRACE:", out["trace"])
    print("\nANSWER:\n", out["answer"])
    print(f"\n[{len(out['sources'])} sources]")
