"""The bundled tables as one list of records, each with its sources resolved.

Nothing in this module computes a figure. It loads what tools/sync_upstream.py copied
from Taza's published repositories and gives every record the same shape, so a tool
can hand back the rule, the official source, the date it was checked and the table
it came from without knowing which repository it lives in.
"""
import datetime
import json
import os

from ._upstream import dubai_home_running_costs as running
from ._upstream import dubai_move_in_costs as move_in
from ._upstream import dubai_property_rules as property_rules

_HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    with open(os.path.join(_HERE, "data", name), encoding="utf-8") as f:
        return json.load(f)


MANIFEST = _load("manifest.json")
EMIRATES = _load("emirates_rules.json")
GLOSSARY = _load("glossary.json")
GOLDEN_VISA_HISTORY = _load("golden_visa_history.json")

GITHUB = "https://github.com/taza-ae/"
PAGE_HOME = "https://taza.ae/"
PAGE_BUY = "https://taza.ae/buy/"
PAGE_BUY_COSTS = "https://taza.ae/buy/#bi-costs"
PAGE_RENT = "https://taza.ae/management/#mg-lease"
PAGE_GOLDEN_VISA = "https://taza.ae/golden-visa/"
PAGE_SOURCES = "https://taza.ae/data-sources/"

# What each table is, in the words a tool result shows.
TABLES = {
    "dubai-property-rules": "Dubai purchase, mortgage, rent and Golden Visa rules",
    "uae-emirates-property-rules": "Property rules of the seven emirates, side by side",
    "dubai-move-in-costs": "Every payment before the keys of a rented home in Dubai",
    "dubai-home-running-costs": "Dubai utility tariffs, municipal fees, road tolls and parking",
    "dubai-rent-cheques": "Rent cheque schedules and dirham amounts in words",
    "dubai-property-glossary": "Dubai property terms in English and Arabic",
    "dubai-golden-visa-line": "History of the Golden Visa rule for property owners",
    "makani": "Dubai Makani numbers to coordinates and back",
}


def table_info(table):
    """Where a table lives and the commit this server was built from."""
    for b in MANIFEST["built_from"]:
        if b["repository"] == "taza-ae/" + table:
            return {"name": table, "about": TABLES[table], "url": b["url"], "version": b["version"],
                    "released": b["released"], "commit": b["commit"][:7]}
    raise KeyError(table)


def _is_taza(url):
    return isinstance(url, str) and url.startswith("https://taza.ae")


def _first_taza(value):
    if _is_taza(value):
        return value
    if isinstance(value, (list, tuple)):
        for v in value:
            if _is_taza(v):
                return v
    return None


def _sources(refs, catalogue):
    out = []
    for ref in refs or []:
        s = catalogue[ref["id"]]
        item = {"title": s["title"], "publisher": s.get("publisher"), "url": s.get("url"), "where": ref.get("where")}
        if s.get("archive"):
            item["archived_copy"] = s["archive"]
        if s.get("kind") and s["kind"] != "primary":
            item["kind"] = s["kind"]
        if ref.get("quote_ar"):
            item["quote_ar"] = ref["quote_ar"]
        out.append(item)
    return out


_KEEP = ("value", "unit", "formula", "applies_to", "payer", "conditions", "note", "law", "article",
         "effective_from", "effective_from_basis", "effective_to", "checked", "confidence",
         "title_ar", "summary_ar", "replaced_by", "negotiable", "returned", "stage", "basis", "vat")


def _record(table, rec, title, place, topic, sources, page, status=None):
    out = {"ref": table + ":" + rec["id"], "table": table, "id": rec["id"], "title": title,
           "place": place, "topic": topic}
    if status is None:
        status = "replaced" if rec.get("effective_to") else "current"
    out["status"] = status
    for k in _KEEP:
        if rec.get(k) not in (None, "", []):
            out[k] = rec[k]
    out["sources"] = sources
    out["taza_page"] = page
    return out


_RULES_PAGES = {"purchase": PAGE_BUY, "mortgage": PAGE_BUY, "rent": PAGE_RENT, "golden_visa": PAGE_GOLDEN_VISA}
_EMIRATE_NAMES = {e["id"]: e["name_en"] for e in EMIRATES["emirates"]}
_EMIRATE_NAMES["uae"] = "United Arab Emirates (federal)"
_TOPIC_TITLES = {t["id"]: t["title_en"] for t in EMIRATES["topics"] + EMIRATES["federal_topics"]}


def _build():
    records = []
    cat = property_rules.data["sources"]
    for r in property_rules.data["rules"]:
        # cbuae.* rules are federal: they bind banks in every emirate
        place = "uae" if r["id"].startswith(("cbuae.", "uae.")) else "dubai"
        page = _first_taza(r.get("see_also")) or _RULES_PAGES[r["topic"]]
        records.append(_record("dubai-property-rules", r, r["title"], place, r["topic"], _sources(r["sources"], cat), page))

    cat = EMIRATES["sources"]
    for r in EMIRATES["records"]:
        title = "%s: %s" % (_EMIRATE_NAMES[r["emirate"]], _TOPIC_TITLES.get(r["topic"], r["topic"]))
        if r["status"] == "replaced":
            title += " (earlier rule)"
        page = PAGE_RENT if r["topic"].startswith("rent.") or r["topic"] == "body.disputes" else (
            PAGE_GOLDEN_VISA if r["topic"] == "fed.golden_visa" else PAGE_BUY)
        rec = _record("uae-emirates-property-rules", r, title, r["emirate"], r["topic"],
                      _sources(r.get("sources"), cat), page, status=r["status"])
        rec["summary"] = r["summary_en"]
        records.append(rec)

    cat = move_in.SOURCES
    for r in move_in.ITEMS:
        records.append(_record("dubai-move-in-costs", r, r["title"], "dubai", "move_in." + r["step"],
                               _sources(r["sources"], cat), PAGE_HOME))

    cat = running.data["sources"]
    for r in running.data["rules"]:
        records.append(_record("dubai-home-running-costs", r, r["title"], "dubai", r["topic"],
                               _sources(r["sources"], cat), PAGE_BUY_COSTS))
    return records


RECORDS = _build()


def today():
    return datetime.date.today().isoformat()


def in_force(rec, on):
    start, end = rec.get("effective_from"), rec.get("effective_to")
    return not (start and on < start) and not (end and on > end)


def undated_on(rec, on):
    """True when `on` lies before the day this record was checked and the source gives no start
    date: the table then does not know whether the rule already applied on that day."""
    return bool(on and not rec.get("effective_from") and rec.get("checked") and on < rec["checked"])


def find(rule_id, on=None):
    """Records with this id ('table:id' or a bare id), newest first.

    With `on`, only the versions in force that day; without it, versions in force today
    first, then earlier ones.
    """
    table, _, bare = rule_id.rpartition(":")
    hits = [r for r in RECORDS if r["id"] == bare and (not table or r["table"] == table)]
    if on:
        return [r for r in hits if in_force(r, on)]
    now = today()
    return sorted(hits, key=lambda r: (r["status"] != "current", not in_force(r, now), r.get("effective_from") or ""))


def by_ids(table, ids, on=None):
    """The records a calculator used: one per id, the version in force on `on`."""
    out = []
    for rid in ids:
        hits = find(table + ":" + rid, on or today()) or find(table + ":" + rid)
        if hits:
            out.append(hits[0])
    return out


def all_sources():
    """Every official source the tables cite, for SOURCES.md and the coverage tool."""
    rows = []

    def add(table, catalogue):
        for sid in sorted(catalogue):
            s = catalogue[sid]
            rows.append({"table": table, "title": s["title"], "publisher": s.get("publisher"),
                         "url": s.get("url"), "checked": s.get("checked")})

    add("dubai-property-rules", property_rules.data["sources"])
    add("uae-emirates-property-rules", EMIRATES["sources"])
    add("dubai-move-in-costs", move_in.SOURCES)
    add("dubai-home-running-costs", running.data["sources"])
    seen = set()
    for t in GLOSSARY["terms"]:
        key = (t["source_ar"], t["source_ar_url"])
        if t["source_ar"] and key not in seen:
            seen.add(key)
            rows.append({"table": "dubai-property-glossary", "title": t["source_ar"], "publisher": None,
                         "url": t["source_ar_url"], "checked": None})
    for row in GOLDEN_VISA_HISTORY["timeline"]:
        if row["source_type"] == "official":
            for url in row["urls"]:
                if ("dubai-golden-visa-line", url) not in seen:
                    seen.add(("dubai-golden-visa-line", url))
                    rows.append({"table": "dubai-golden-visa-line", "title": row["when"] + ": " + row["change"][:70],
                                 "publisher": None, "url": url, "checked": row["checked"]})
    return rows
