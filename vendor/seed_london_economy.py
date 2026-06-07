"""London Datastore parser: borough taxpayer INCOME (HMRC Survey of Personal Incomes,
dataset 2g1nq). Pure fetch + parse only - no storage, no keys.

Source: "Average Income of Tax Payers, Borough" -> sheet "Total Income"
(per tax year: Number of Individuals, Mean GBP, Median GBP; borough rows). Uses the
latest tax-year column that actually carries data and states that year in every chunk.
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from seed_london_imd2019 import _get, extract_sheet_rows  # noqa: E402

DATASTORE = "https://data.london.gov.uk"
DATASET_ID = "2g1nq"
SHEET = "Total Income"
_GSS = re.compile(r"^E09\d{6}$")   # London local authorities (E09000001-033)


def resolve_xlsx():
    """Resolve the income xlsx URL from the live dataset (no stale UUID)."""
    d = json.loads(_get(f"{DATASTORE}/api/v2/dataset/{DATASET_ID}", headers={"Accept": "application/json"}))
    ds = d.get("dataset", d)
    items = list((ds.get("resources") or {}).values())
    xlsx = [x.get("url") or "" for x in items
            if isinstance(x, dict) and (x.get("url") or "").lower().split("?")[0].endswith(".xlsx")]
    for u in xlsx:
        if "income" in u.lower():
            return u
    return xlsx[0] if xlsx else None


def _money(v):
    s = str(v or "").strip().replace(",", "").replace("£", "")
    try:
        return int(round(float(s)))
    except (TypeError, ValueError):
        return None


def _yk(y):  # "2018-19" -> 2018
    return int(y[:4])


def parse_income(rows):
    """Total Income sheet -> {gss: {area, years:{yr:{mean,median,n}}}}, [years]."""
    if len(rows) < 4:
        return {}, []
    yrow = rows[0]
    blocks, c = [], 2  # year blocks start col 2, step 3
    while c < len(yrow):
        yr = (yrow[c] or "").strip()
        if re.match(r"\d{4}-\d{2}$", yr):
            blocks.append((yr, c, c + 1, c + 2))  # (year, Number, Mean, Median)
        c += 3
    data = {}
    for r in rows[2:]:
        gss = (r[0] if r else "").strip()
        if not _GSS.match(gss):
            continue
        area = (r[1] if len(r) > 1 else "").strip()
        yrs = {}
        for yr, nc, mc, dc in blocks:
            mean = _money(r[mc]) if mc < len(r) else None
            med = _money(r[dc]) if dc < len(r) else None
            n = _money(r[nc]) if nc < len(r) else None
            if mean or med:
                yrs[yr] = {"mean": mean, "median": med, "n": n}
        if yrs:
            data[gss] = {"area": area, "years": yrs}
    return data, [b[0] for b in blocks]


def _latest_with_data(data):
    allyears = set()
    for v in data.values():
        allyears |= set(v["years"])
    ys = sorted(allyears, key=_yk)
    for y in reversed(ys):  # latest year where >=20 boroughs carry a median
        if sum(1 for v in data.values() if v["years"].get(y, {}).get("median")) >= 20:
            return y
    return ys[-1] if ys else None


def build_facts(data):
    latest = _latest_with_data(data)
    if not latest:
        return [], None
    base = None  # baseline ~10y earlier for a cash-terms trend
    for v in data.values():
        for y in v["years"]:
            if _yk(y) <= _yk(latest) - 10 and v["years"][y].get("median"):
                if base is None or _yk(y) > _yk(base):
                    base = y
    facts, rankable = [], []
    for gss in sorted(data):
        area, ys = data[gss]["area"], data[gss]["years"]
        cur = ys.get(latest, {})
        mean, med, n = cur.get("mean"), cur.get("median"), cur.get("n")
        if med is None and mean is None:
            continue
        rankable.append((gss, area, med if med is not None else mean))
        trend = ""
        b = ys.get(base, {}) if base else {}
        if base and b.get("median") and med:
            dd = med - b["median"]; pct = round(100 * dd / b["median"])
            trend = (f" Trend: the median was about £{b['median']:,} in {base}, so it has "
                     f"{'risen' if dd >= 0 else 'fallen'} roughly {abs(pct)}% in cash terms over the "
                     f"decade (not adjusted for inflation).")
        npart = f" across about {n:,} taxpayers" if n else ""
        text = (f"Average income of tax payers (HMRC Survey of Personal Incomes), {area} ({gss}), "
                f"{latest} tax year: median income about £{med:,} and mean income about "
                f"£{mean:,} per year{npart}. The median is the typical taxpayer; the mean is "
                f"pulled up by high earners.{trend} Source: London Datastore (HMRC Survey of Personal "
                f"Incomes). {latest} is the latest borough-level SPI tax year published.")
        facts.append({"gss": gss, "area": area, "text": text[:1800], "kind": "borough",
                      "indicators": ["income", "median income", "mean income", "taxpayer earnings",
                                     "economy", "money"]})
    rankable.sort(key=lambda t: (t[2] is not None, t[2] or 0), reverse=True)
    items = "; ".join(f"{i}. {area} ({gss}, £{v:,})" for i, (gss, area, v) in enumerate(rankable, 1))
    facts.append({"gss": "ALL", "area": "London (all boroughs)", "kind": "league",
                  "indicators": ["income", "ranking", "median income", "economy"],
                  "text": (f"Average income of tax payers, {latest}: London boroughs ranked by median "
                           f"taxpayer income, highest to lowest (£ per year): {items}. Source: "
                           f"London Datastore (HMRC Survey of Personal Incomes).")[:1800]})
    return facts, latest
