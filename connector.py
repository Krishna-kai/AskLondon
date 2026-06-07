"""connector.py - the London data connector.

Turns London open-data source rows into natural-language FACT CHUNKS carrying the
exact value + provenance, so they are retrievable by hybrid search while never
losing the number. Uses the same parse logic as the bundled London Datastore
parsers, generalized to a richer fact schema that ALSO feeds the entity graph (graphstore.py):

  fact = {
    id, gss, borough, indicator, indicator_label, period, value, unit,
    source, source_title, source_url, text
  }

Add a new source by writing one `*_facts(path) -> list[fact]` adapter and listing
it in load_fixtures(). Live fetch (DataPress / Fingertips / NOMIS APIs) plugs into
the same adapters tomorrow; today we read the CSVs already cached in data/.
"""
from __future__ import annotations

import csv
import os
import re

GSS_LONDON = "E09"   # London borough GSS codes start E09xxxxxxx


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


# ── OHID Fingertips (health: life expectancy by borough/sex/period) ───────────
def fingertips_facts(path: str, limit: int | None = None,
                     latest_only: bool = True) -> list[dict]:
    """One fact per (borough, indicator, sex). latest_only keeps the most recent
    period per group so the corpus reads as 'current London', not a time series."""
    best: dict[str, tuple[str, dict]] = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            gss = (row.get("Area Code") or "").strip()
            val = (row.get("Value") or "").strip()
            if not gss.startswith(GSS_LONDON) or not val:
                continue
            name = (row.get("Area Name") or "").strip()
            sex = (row.get("Sex") or "").strip()
            period = (row.get("Time period") or "").strip()
            ind_name = (row.get("Indicator Name") or "").strip()
            iid = (row.get("Indicator ID") or "").strip()
            key = f"{_slug(ind_name)}__{_slug(sex)}" if sex else _slug(ind_name)
            label = f"{ind_name} ({sex})" if sex else ind_name
            text = (f"{label} in {name} ({gss}), {period}: {val} years. "
                    f"Source: OHID Fingertips, indicator {iid}.")
            fact = {
                "id": f"fingertips:{gss}:{key}:{period}",
                "gss": gss, "borough": name, "indicator": key,
                "indicator_label": label, "period": period, "value": val,
                "unit": "years", "source": "fingertips",
                "source_title": "OHID Fingertips: Life expectancy at birth (London boroughs)",
                "source_url": "https://fingertips.phe.org.uk/", "text": text,
            }
            sortable = (row.get("Time period Sortable") or period or "")
            gkey = f"{gss}:{key}" if latest_only else fact["id"]
            if gkey not in best or sortable > best[gkey][0]:
                best[gkey] = (sortable, fact)
    facts = [fc for _, fc in best.values()]
    facts.sort(key=lambda x: (x["borough"], x["indicator"]))
    return facts[:limit] if limit else facts


# ── ONS NOMIS (economy: claimant count by borough) ────────────────────────────
def nomis_facts(path: str, limit: int | None = None) -> list[dict]:
    facts: list[dict] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            gss = (row.get("GEOGRAPHY_CODE") or "").strip()
            val = (row.get("OBS_VALUE") or "").strip()
            if not gss.startswith(GSS_LONDON) or not val:
                continue
            name = (row.get("GEOGRAPHY_NAME") or "").strip()
            text = (f"Claimant count (unemployment-related benefit claimants) in "
                    f"{name} ({gss}): {val}. Source: ONS NOMIS dataset NM_1_1.")
            facts.append({
                "id": f"nomis:{gss}:claimant_count", "gss": gss, "borough": name,
                "indicator": "claimant_count", "indicator_label": "Claimant count",
                "period": "", "value": val, "unit": "claimants", "source": "nomis",
                "source_title": "ONS NOMIS: Claimant count (London boroughs)",
                "source_url": "https://www.nomisweb.co.uk/", "text": text,
            })
            if limit and len(facts) >= limit:
                break
    return facts


def load_fixtures(data_dir: str, limit: int | None = None,
                  include_economy: bool = False) -> list[dict]:
    """London sources. Health (fingertips) is local; economy (HMRC income) fetches
    live from the London Datastore when include_economy=True (the ingest/connector run).
    Other callers (tests) stay offline by default."""
    facts: list[dict] = []
    fp = os.path.join(data_dir, "fingertips_ind90366.csv")
    if os.path.exists(fp):
        facts += fingertips_facts(fp, limit)
    nm = os.path.join(data_dir, "nomis_nm_1_1.csv")
    if os.path.exists(nm):
        facts += nomis_facts(nm, limit)
    if include_economy:
        try:
            import economy
            econ = economy.economy_facts(limit)  # income + housing + deprivation
            facts += econ
            print(f"  [economy] +{len(econ)} facts (live: income + housing + deprivation)")
        except Exception as e:  # noqa: BLE001 - economy is best-effort
            print(f"  [economy] skipped: {repr(e)[:120]}")
    return facts
