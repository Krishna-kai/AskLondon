"""economy.py - London borough INCOME (HMRC Survey of Personal Incomes) adapter.

The income / economy adapter. Uses the proven fetch + parse from the bundled
seed_london_economy.py parser (London Datastore dataset 2g1nq) rather than re-writing it,
and maps its income facts into the connector's fact schema (so they embed into the
store and build graph edges like any other source).

Fetches live at ingest time (the connector run); the built index is the cache, so the
agent never fetches. Best-effort: if the datastore is unreachable, returns [].
"""
from __future__ import annotations

import json
import os
import sys

# the London Datastore parsers live in vendor/
_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)


def income_facts(limit: int | None = None) -> list[dict]:
    from seed_london_economy import (resolve_xlsx, parse_income, build_facts,
                                     SHEET, DATASET_ID, DATASTORE)
    from seed_london_imd2019 import extract_sheet_rows, _get

    url = resolve_xlsx()
    if not url:
        return []
    rows = extract_sheet_rows(_get(url), SHEET)
    data, _years = parse_income(rows)
    raw, latest = build_facts(data)
    src_url = f"{DATASTORE}/dataset/average-income-of-tax-payers-borough-{DATASET_ID}"

    facts: list[dict] = []
    for f in raw:
        gss = f["gss"]
        league = f.get("kind") == "league"
        median = None
        if not league:
            median = (data.get(gss, {}).get("years", {}).get(latest, {}) or {}).get("median")
        facts.append({
            "id": f"income:{gss}:{latest}",
            "gss": gss if gss != "ALL" else "E09-ALL-income",
            "borough": f["area"],
            "indicator": "income_ranking" if league else "median_income",
            "indicator_label": ("Taxpayer income ranking (HMRC SPI)" if league
                                else "Median taxpayer income (HMRC SPI)"),
            "period": latest,
            "value": str(median) if median else "",
            "unit": "GBP/year",
            "source": "datastore-hmrc-spi",
            "source_title": "London Datastore: Average Income of Tax Payers, Borough (HMRC SPI)",
            "source_url": src_url,
            "text": f["text"],
        })
    return facts[:limit] if limit else facts


def housing_facts(limit: int | None = None) -> list[dict]:
    """Housing affordability (house price to earnings ratio) - the affordability lens.
    Reuses seed_london_housing.py. Carries the ratio value, so graph-rank answers
    'least/most affordable borough' exactly."""
    from seed_london_housing import resolve_xlsx, build_facts, _get, DATASET_ID, DATASTORE
    url = resolve_xlsx()
    if not url:
        return []
    src_url = f"{DATASTORE}/dataset/ratio-of-house-prices-to-earnings-borough-{DATASET_ID}"
    facts = []
    for i, f in enumerate(build_facts(_get(url))):
        league = f.get("kind") == "league"
        gss = f["gss"]
        facts.append({
            "id": f"housing:{gss}:{i}",
            "gss": gss if gss != "ALL" else "E09-ALL-housing",
            "borough": f.get("area", ""),
            "indicator": "affordability_ranking" if league else "house_price_to_earnings",
            "indicator_label": ("Housing affordability ranking" if league
                                else "House price to earnings ratio"),
            "period": str(f.get("year", "")),
            "value": "" if league else str(f.get("ratio", "")),
            "unit": "ratio (price/earnings)",
            "source": "datastore-housing",
            "source_title": "London Datastore: Housing affordability (house price to earnings ratio)",
            "source_url": src_url, "text": f["text"],
        })
    return facts[:limit] if limit else facts


def deprivation_facts(limit: int | None = None) -> list[dict]:
    """Deprivation (Indices of Deprivation 2019) - the inequality lens that pairs with
    income. Reuses seed_london_imd2019.py (two-sheet assemble). Text-only (no single
    numeric value), so ranking comes from its league chunk via vector retrieval."""
    from seed_london_imd2019 import (resolve_xlsx, build_facts, extract_sheet_rows,
                                     _get, DATASET_ID, DATASTORE)
    res = resolve_xlsx()
    url = res[0] if isinstance(res, tuple) else res
    if not url:
        return []
    xb = _get(url)
    raw = build_facts(extract_sheet_rows(xb, "Borough summary measures"),
                      extract_sheet_rows(xb, "Borough domain summaries"))
    src_url = f"{DATASTORE}/dataset/indices-of-deprivation-{DATASET_ID}"
    facts = []
    for i, f in enumerate(raw):
        league = f.get("kind") == "league"
        gss = f["gss"]
        facts.append({
            "id": f"imd:{gss}:{i}",
            "gss": gss if gss != "ALL" else "E09-ALL-imd",
            "borough": f.get("area", ""),
            "indicator": "deprivation_ranking" if league else "deprivation_imd",
            "indicator_label": ("Deprivation ranking (IMD 2019)" if league
                                else "Index of Multiple Deprivation 2019"),
            "period": "2019", "value": "", "unit": "",
            "source": "datastore-imd2019",
            "source_title": "London Datastore: Indices of Deprivation 2019",
            "source_url": src_url, "text": f["text"],
        })
    return facts[:limit] if limit else facts


def employment_facts(limit: int | None = None) -> list[dict]:
    """Employment rate (%) per borough from ONS Annual Population Survey via Nomis API.
    Live fetch; variable=45 is employment rate for ages 16-64."""
    import csv
    import io
    import urllib.request

    boroughs = ",".join(f"E09000{i:03d}" for i in range(1, 34))
    url = (f"https://www.nomisweb.co.uk/api/v01/dataset/NM_17_5.data.csv"
           f"?geography={boroughs}&variable=45&measures=20599&time=latest"
           f"&select=DATE_NAME,GEOGRAPHY_NAME,GEOGRAPHY_CODE,OBS_VALUE")
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "AskLondon/1.0")
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = list(csv.DictReader(io.StringIO(r.read().decode())))

    facts: list[dict] = []
    for row in rows:
        gss = (row.get("GEOGRAPHY_CODE") or "").strip()
        val = (row.get("OBS_VALUE") or "").strip()
        name = (row.get("GEOGRAPHY_NAME") or "").strip()
        period = (row.get("DATE_NAME") or "").strip()
        if not gss.startswith("E09") or not val:
            continue
        text = (f"Employment rate in {name} ({gss}), {period}: {val}% of working-age "
                f"population (aged 16-64) in employment. Source: ONS Annual Population "
                f"Survey via Nomis.")
        facts.append({
            "id": f"nomis:{gss}:employment_rate:{period}",
            "gss": gss, "borough": name,
            "indicator": "employment_rate",
            "indicator_label": "Employment rate (ONS APS)",
            "period": period, "value": val, "unit": "%",
            "source": "nomis-aps",
            "source_title": "ONS Annual Population Survey: Employment rate (London boroughs)",
            "source_url": "https://www.nomisweb.co.uk/",
            "text": text,
        })
    return facts[:limit] if limit else facts


def _cache_path() -> str:
    try:
        import config
        d = config.DATA_DIR
    except Exception:  # noqa: BLE001 - economy.py stays usable without config
        d = "data"
    return os.path.join(d, "economy_cache.json")


def economy_facts(limit: int | None = None) -> list[dict]:
    """The economy bundle: income + housing affordability + deprivation + employment.

    Best-effort AND cached: a good live fetch refreshes data/economy_cache.json; if the London
    Datastore is down (or a source returns nothing), the cached facts are used instead, so the app
    keeps all five sources through an outage rather than silently dropping to two. The bundled health
    CSV already works this way; this gives the economy sources the same resilience.
    """
    path = _cache_path()
    try:
        cache = json.load(open(path))
    except Exception:  # noqa: BLE001 - no cache yet
        cache = {}
    out, refreshed = [], False
    for name, fn in (("income", income_facts), ("housing", housing_facts),
                     ("deprivation", deprivation_facts), ("employment", employment_facts)):
        facts = []
        try:
            facts = fn(limit)
        except Exception as e:  # noqa: BLE001
            print(f"  [economy:{name}] live fetch failed: {repr(e)[:80]}")
        if facts:
            cache[name] = facts            # refresh cache on a good live fetch
            refreshed = True
            out += facts
            print(f"  [economy:{name}] +{len(facts)} (live)")
        elif cache.get(name):              # live empty/failed -> cached fallback
            cached = cache[name][:limit] if limit else cache[name]
            out += cached
            print(f"  [economy:{name}] +{len(cached)} (cached fallback - live unavailable)")
        else:
            print(f"  [economy:{name}] no data (live failed, no cache)")
    if refreshed:
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            json.dump(cache, open(path, "w"))
        except Exception as e:  # noqa: BLE001
            print(f"  [economy] cache write failed: {repr(e)[:80]}")
    return out
