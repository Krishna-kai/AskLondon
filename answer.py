"""answer.py - the end-to-end brain (a lean cousin of the R1-R7 graph).

retrieve -> build [Source ID: N] cited context -> answer with Nemotron (LLM_MODE=nim)
or a deterministic evidence-assembled draft (LLM_MODE=test) -> persona-framed cited
answer. The R1-R7 graph (london_report_graph.py) ports in over this same seam; this
is the minimum that runs end to end today and proves the contract.

Citation contract is the IDP-example pattern: numbered sources in context, system
prompt forbids any figure not traceable to a [Source ID].
"""
from __future__ import annotations

import json
import urllib.request

import config
import retrieval

PERSONAS = {
    "citizen": "a London resident who wants a clear, plain-English answer",
    "analyst": "a data analyst who wants exact figures with their sources",
    "cfo": "a budget owner who wants the affordability / investment angle",
    "health": "a public-health lead who wants the health-inequality read",
}


def _context(evidence: list[dict]) -> str:
    return "\n".join(f"[Source ID: {e['sid']}] {e['content']}" for e in evidence) \
        or "(no evidence retrieved)"


def _nim_answer(question: str, persona: str, ctx: str) -> str:
    sys = (f"You are Ask London, answering for {PERSONAS.get(persona, PERSONAS['citizen'])}. "
           "Answer ONLY from the numbered sources. Cite every figure as [Source ID: N]. "
           "Give the exact value, borough and period. Never invent a number; if the "
           "sources cannot answer, say so plainly.")
    body = {"model": config.NIM_MODEL, "temperature": 0, "max_tokens": 600,
            "messages": [{"role": "system", "content": sys},
                         {"role": "user",
                          "content": f"Question: {question}\n\nSources:\n{ctx}"}]}
    req = urllib.request.Request(config.NIM_BASE_URL + "/chat/completions",
                                 data=json.dumps(body).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {config.NIM_API_KEY}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.load(r)
    return (d["choices"][0]["message"]["content"] or "").strip()


def _test_answer(question: str, evidence: list[dict]) -> str:
    """Deterministic, no-LLM draft: assemble the cited evidence. Proves the
    contract without a key; not a quality answer (same role as LONDON_LLM_MODE=test)."""
    if not evidence:
        return "I do not have data to answer that yet."
    out = ["Based only on the cited London open data:"]
    for e in evidence[:4]:
        out.append(f"- {e['content']} [Source ID: {e['sid']}]")
    return "\n".join(out)


def ask(question: str, persona: str = "citizen", k: int = 6) -> dict:
    r = retrieval.retrieve(question, k=k)
    ev = r["evidence"]
    ctx = _context(ev)
    if config.LLM_MODE == "nim" and config.NIM_API_KEY:
        answer = _nim_answer(question, persona, ctx)
    else:
        answer = _test_answer(question, ev)
    return {"question": question, "persona": persona, "answer": answer,
            "boroughs": r["boroughs"],
            "sources": [{"sid": e["sid"], "via": e["via"], "content": e["content"]}
                        for e in ev]}


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Is life expectancy higher for women than men in Camden?"
    print(config.banner())
    print(json.dumps(ask(q), indent=2))
