"""London Datastore parser: Indices of Deprivation 2019, by borough (dataset 2l15g).

Pure fetch + parse only - resolves the live xlsx, extracts the borough sheets with the
stdlib (zipfile + xml, no openpyxl), and builds per-borough + league deprivation facts.
Also provides the shared `_get` (HTTP) and `extract_sheet_rows` (stdlib xlsx reader) used
by the other Datastore parsers. No storage, no keys, no external service.

Source: dataset 2l15g -> "ID 2019 for London.xlsx" -> "Borough summary measures" +
"Borough domain summaries" sheets (33 boroughs, IMD 2019 score/rank by domain).
"""
from __future__ import annotations

import io
import re
import urllib.request
import zipfile
from xml.etree import ElementTree as ET

DATASTORE = "https://data.london.gov.uk"
DATASET_ID = "2l15g"
SHEET_NAME = "Borough summary measures"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_GSS = re.compile(r"^E\d{8}$")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

import json  # noqa: E402  (used by resolve_xlsx)


# ── http ──────────────────────────────────────────────────────────────────────
def _get(url, headers=None, timeout=120):
    req = urllib.request.Request(url, headers=headers or {})
    req.add_header("User-Agent", UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ── resolve the ID2019 xlsx URL from the live dataset (no stale UUID) ─────────
def resolve_xlsx():
    d = json.loads(_get(f"{DATASTORE}/api/dataset/{DATASET_ID}",
                        headers={"Accept": "application/json"}))
    ds = d.get("dataset", d)
    res = ds.get("resources") or {}
    items = list(res.values()) if isinstance(res, dict) else res
    cands = []
    for x in items:
        if not isinstance(x, dict):
            continue
        title = (x.get("title") or x.get("name") or "")
        url = x.get("url") or ""
        if not url.lower().split("?")[0].endswith(".xlsx") or "2019" not in title:
            continue
        tl = title.lower()
        if "ward" in tl:
            score = 0
        elif "id 2019 for london" in tl:
            score = 3
        elif "borough" in tl or "for london" in tl:
            score = 2
        else:
            score = 1
        cands.append((score, url, title))
    cands.sort(reverse=True)
    if cands and cands[0][0] > 0:
        return cands[0][1], cands[0][2]
    return None, None


# ── stdlib xlsx -> rows (no openpyxl) ─────────────────────────────────────────
def _col(ref):
    m = re.match(r"([A-Z]+)\d+", ref)
    if not m:
        return 0
    c = 0
    for ch in m.group(1):
        c = c * 26 + (ord(ch) - 64)
    return c - 1


def extract_sheet_rows(xlsx_bytes, sheet_name):
    z = zipfile.ZipFile(io.BytesIO(xlsx_bytes))
    ss = []
    sx = ET.fromstring(z.read("xl/sharedStrings.xml"))
    for si in sx.findall(f"{NS}si"):
        ss.append("".join(t.text or "" for t in si.iter(f"{NS}t")))
    wb = z.read("xl/workbook.xml").decode("utf8", "ignore")
    sheets = re.findall(r'<sheet[^>]*?name="([^"]+)"[^>]*?(?:r:id|r:Id)="(rId\d+)"', wb)
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf8", "ignore")
    relmap = dict(re.findall(r'Id="(rId\d+)"\s+Type="[^"]+"\s+Target="([^"]+)"', rels))
    target = None
    for nm, rid in sheets:
        if nm.strip().lower() == sheet_name.lower():
            target = relmap.get(rid, "").split("/")[-1]
            break
    if not target:
        raise RuntimeError(f"sheet {sheet_name!r} not found; have {[s[0] for s in sheets]}")
    x = ET.fromstring(z.read("xl/worksheets/" + target))
    rows = []
    for row in x.iter(f"{NS}row"):
        cells = {}
        for c in row.findall(f"{NS}c"):
            ref, t, v = c.get("r", ""), c.get("t"), c.find(f"{NS}v")
            val = ""
            if v is not None and v.text is not None:
                val = ss[int(v.text)] if t == "s" else v.text
            else:
                istag = c.find(f"{NS}is")
                if istag is not None:
                    val = "".join(tt.text or "" for tt in istag.iter(f"{NS}t"))
            cells[_col(ref)] = val
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


# ── deprivation facts ─────────────────────────────────────────────────────────
_DOMAINS = ["Income", "Employment", "Education, Skills and Training",
            "Health Deprivation and Disability", "Crime",
            "Barriers to Housing and Services", "Living Environment"]
_DOMAIN_SHORT = {"Income": "Income", "Employment": "Employment",
                 "Education, Skills and Training": "Education",
                 "Health Deprivation and Disability": "Health",
                 "Crime": "Crime",
                 "Barriers to Housing and Services": "Barriers to housing & services",
                 "Living Environment": "Living environment"}


def _hdr_index(header, name):
    nl = name.strip().lower()
    for i, h in enumerate(header):
        if (h or "").strip().lower() == nl:
            return i
    return None


def _num(s):
    s = (s or "").strip()
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _fmt(x):
    if x is None:
        return "n/a"
    return str(int(x)) if float(x).is_integer() else f"{x:.2f}"


def _map_summary(rows):
    out = {}
    if len(rows) < 2:
        return out
    header = [(h or "").strip() for h in rows[0]]
    i_score = _hdr_index(header, "IMD - Average score")
    i_rank = _hdr_index(header, "IMD - Rank of average rank")
    for r in rows[1:]:
        gss = (r[0] if r else "").strip()
        if not _GSS.match(gss):
            continue
        out[gss] = {"area": (r[1] if len(r) > 1 else "").strip(),
                    "imd_score": _num(r[i_score]) if i_score is not None and i_score < len(r) else None,
                    "imd_natrank": _num(r[i_rank]) if i_rank is not None and i_rank < len(r) else None}
    return out


def _map_domains(rows):
    out = {}
    if len(rows) < 2:
        return out
    header = [(h or "").strip() for h in rows[0]]
    idx = {d: (_hdr_index(header, f"{d} - Average score"),
               _hdr_index(header, f"{d} - Rank of average score")) for d in _DOMAINS}
    for r in rows[1:]:
        gss = (r[0] if r else "").strip()
        if not _GSS.match(gss):
            continue
        dm = {}
        for d in _DOMAINS:
            si, ri = idx[d]
            dm[d] = {"score": _num(r[si]) if si is not None and si < len(r) else None,
                     "natrank": _num(r[ri]) if ri is not None and ri < len(r) else None}
        out[gss] = dm
    return out


def build_facts(summary_rows, domain_rows):
    """Per-borough deprivation chunks (overall IMD + 7 domain scores/ranks) plus league
    chunks (overall + key domains) so ranking questions retrieve the full ordering."""
    summ, doms = _map_summary(summary_rows), _map_domains(domain_rows)
    gss_list = [g for g in summ if g in doms] or list(summ)
    facts = []
    for gss in gss_list:
        s, dm, area = summ.get(gss, {}), doms.get(gss, {}), summ.get(gss, {}).get("area", "")
        dom_bits = [f"{_DOMAIN_SHORT[d]} score {_fmt(dm.get(d, {}).get('score'))} "
                    f"(national rank {_fmt(dm.get(d, {}).get('natrank'))})" for d in _DOMAINS]
        text = (f"Indices of Deprivation 2019 (IMD2019), {area} ({gss}). Overall IMD "
                f"average score {_fmt(s.get('imd_score'))}, national rank "
                f"{_fmt(s.get('imd_natrank'))} (1 = most deprived English local authority). "
                f"By domain (higher score and lower rank = more deprived): "
                + "; ".join(dom_bits) + ". Source: London Datastore (Indices of Deprivation 2019).")
        facts.append({"gss": gss, "area": area, "text": text[:1800], "kind": "borough",
                      "indicators": ["IMD2019"] + [_DOMAIN_SHORT[d] for d in _DOMAINS]})

    def _league(label, keyfn, unit):
        ranked = sorted((g for g in gss_list if keyfn(g) is not None), key=keyfn, reverse=True)
        if not ranked:
            return None
        items = "; ".join(f"{i}. {summ[g]['area']} ({g}, {_fmt(keyfn(g))})" for i, g in enumerate(ranked, 1))
        return {"gss": "ALL", "area": "London (all boroughs)", "kind": "league",
                "indicators": ["IMD2019", "ranking", label],
                "text": (f"IMD 2019 London borough ranking by {label}, most to least deprived "
                         f"(1 = most deprived of {len(ranked)} London boroughs; value = {unit}): "
                         f"{items}. Source: London Datastore (Indices of Deprivation 2019).")[:1800]}
    for lg in (
        _league("overall deprivation", lambda g: summ[g].get("imd_score"), "IMD average score"),
        _league("income deprivation", lambda g: doms.get(g, {}).get("Income", {}).get("score"), "income score"),
        _league("employment deprivation", lambda g: doms.get(g, {}).get("Employment", {}).get("score"), "employment score"),
        _league("health deprivation", lambda g: doms.get(g, {}).get("Health Deprivation and Disability", {}).get("score"), "health score"),
        _league("crime deprivation", lambda g: doms.get(g, {}).get("Crime", {}).get("score"), "crime score"),
    ):
        if lg:
            facts.append(lg)
    return facts
