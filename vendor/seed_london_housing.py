"""London Datastore parser: borough HOUSING AFFORDABILITY (ratio of median house price
to median earnings, residence-based; ONS, dataset 2z04n). Pure fetch + parse only.

Source: "Ratio of House Prices to Earnings, Borough" -> sheets "Median Earnings to Prices
ratio" + "Lower Quartile ratio" (borough x year; suppressed cells are [x]). Takes the
LATEST non-suppressed year per borough. Higher ratio = less affordable.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from seed_london_imd2019 import extract_sheet_rows  # noqa: E402

DATASTORE = "https://data.london.gov.uk"
DATASET_ID = "2z04n"
RESOURCE_HINT = "residence-based"
MEDIAN_SHEET = "Median Earnings to Prices ratio"
LQ_SHEET = "Lower Quartile ratio"
_GSS = re.compile(r"^E09\d{6}$")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def _get(url, headers=None, timeout=120):
    req = urllib.request.Request(url, headers=headers or {})
    req.add_header("User-Agent", UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def resolve_xlsx():
    raw = _get(f"{DATASTORE}/api/v2/dataset/{DATASET_ID}", headers={"Accept": "application/json"})
    d = json.loads(raw)
    ds = d.get("dataset", d)
    items = list((ds.get("resources") or {}).values())
    for x in items:
        if not isinstance(x, dict):
            continue
        url = x.get("url") or ""
        if url.lower().split("?")[0].endswith(".xlsx") and RESOURCE_HINT in url.lower():
            return url
    return None


def _year_cols(header):
    return [(i, str(h).strip()) for i, h in enumerate(header)
            if re.match(r"^(19|20)\d{2}$", str(h).strip())]


def _latest_ratio(row, year_cols):
    """Latest non-suppressed ([x]/[c]/blank) ratio for a borough row -> (val, year)."""
    for i, yr in reversed(year_cols):
        if i < len(row):
            v = str(row[i]).strip()
            try:
                return round(float(v), 1), yr
            except ValueError:
                continue
    return None, None


def _sheet_map(xb, sheet):
    """{gss: (area, ratio, year)} of the latest available ratio per borough from a sheet."""
    out = {}
    try:
        rows = extract_sheet_rows(xb, sheet)
    except Exception:
        return out
    header = next((r for r in rows if _year_cols(r)), rows[0] if rows else [])
    ycols = _year_cols(header)
    for r in rows:
        gss = str(r[0]).strip() if r else ""
        if not _GSS.match(gss):
            continue
        area = str(r[2]).strip() if len(r) > 2 else ""
        val, yr = _latest_ratio(r, ycols)
        if val is not None:
            out[gss] = (area, val, yr)
    return out


def build_facts(xb):
    med = _sheet_map(xb, MEDIAN_SHEET)
    lq = _sheet_map(xb, LQ_SHEET)
    facts = []
    for gss in sorted(med):
        area, ratio, yr = med[gss]
        lq_part = ""
        if gss in lq:
            _, lqr, lqy = lq[gss]
            lq_part = (f" The lower-quartile (entry-level) ratio is {lqr}x ({lqy}), "
                       f"relevant for first-time buyers.")
        text = (f"Housing affordability, {area} ({gss}): the median house price is about {ratio} "
                f"times median annual resident earnings ({yr}) - the residence-based house "
                f"price-to-earnings ratio, the standard affordability measure (higher = less "
                f"affordable).{lq_part} Source: London Datastore / ONS (Ratio of House Prices to Earnings).")
        facts.append({"area": area, "gss": gss, "text": text[:1800], "kind": "borough",
                      "ratio": ratio, "year": yr,
                      "indicators": ["housing", "affordability", "house price to earnings ratio"]})
    ranked = sorted(((f["area"], f["gss"], f["ratio"], f["year"]) for f in facts),
                    key=lambda x: x[2], reverse=True)
    if ranked:
        items = "; ".join(f"{i}. {a} ({g}, {r}x, {y})" for i, (a, g, r, y) in enumerate(ranked, 1))
        facts.append({"area": "London (all boroughs)", "gss": "ALL", "kind": "league",
                      "indicators": ["housing", "affordability", "ranking"],
                      "text": (f"Housing affordability ranking, London boroughs, LEAST to MOST "
                               f"affordable by house-price-to-earnings ratio (higher ratio = less "
                               f"affordable; latest available year per borough): {items}. Source: "
                               f"London Datastore / ONS (Ratio of House Prices to Earnings).")[:1800]})
    return facts
