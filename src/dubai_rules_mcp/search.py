"""Word search over the bundled records, with a firm "not in the tables" answer.

Small on purpose: a few hundred short records need no index library. A query is
split into words, common words are dropped, a handful of everyday synonyms are
added, and each record is scored by the rarity of the words it shares with the
query. A query that asks for prices, rents or a judgement on a deal is recognised
first and turned away, because the tables hold none of that.
"""
import json
import math
import re
import unicodedata

from . import tables

PLACES = {"dubai", "abu_dhabi", "sharjah", "ajman", "umm_al_quwain", "ras_al_khaimah", "fujairah", "uae"}

_STOP = set("""a an the of in on at to for and or is are was be do does did can could may must should what which who
how when where why much many i my we our you your it its this that with by from as if not no any there here about
into than then them they their have has had will would get got need want pay paid costs cost dubai uae me us
please tell explain law rule rules need""".split())

# everyday word -> words the tables use
_SYNONYMS = {
    "foreigner": ["foreigners", "non", "nationals", "expatriate", "freehold", "own"],
    "foreigners": ["non", "nationals", "expatriate", "freehold", "own"],
    "expat": ["expatriate", "foreigners"],
    "expats": ["expatriate", "foreigners"],
    "buy": ["own", "purchase", "sale", "ownership"],
    "buying": ["own", "purchase", "sale", "ownership"],
    "purchase": ["sale", "transfer"],
    "stamp": ["transfer", "registration"],
    "duty": ["fee"],
    "tax": ["fee", "vat"],
    "landlord": ["rent", "lease", "tenancy"],
    "tenant": ["rent", "lease", "tenancy"],
    "evict": ["eviction"],
    "evicted": ["eviction"],
    "raise": ["increase"],
    "hike": ["increase"],
    "deposit": ["security", "deposit"],
    "electricity": ["dewa", "electricity", "slab"],
    "water": ["dewa", "water", "slab"],
    "utilities": ["dewa", "electricity", "water"],
    "utility": ["dewa", "electricity", "water"],
    "toll": ["salik"],
    "tolls": ["salik"],
    "parking": ["parkin", "parking"],
    "loan": ["mortgage", "ltv", "loan"],
    "ltv": ["loan", "value", "mortgage"],
    "downpayment": ["down", "payment"],
    "residency": ["residence", "golden", "visa"],
    "visa": ["golden", "residence", "visa"],
    "commission": ["agency", "commission", "broker"],
    "agent": ["agency", "broker"],
    "offplan": ["off", "plan", "oqood"],
    "plan": ["oqood"],
    "title": ["title", "deed"],
    "register": ["registration", "register"],
    "court": ["disputes", "committee", "tribunal"],
    "dispute": ["disputes"],
    "ac": ["cooling"],
    "chiller": ["cooling"],
    "sewage": ["sewerage"],
}

# questions about the market, which the tables do not hold
_PRICES = re.compile(
    r"\b(price per|per sq\.?\s?(ft|foot|m)|per square|psf|sqft price|average (price|rent)|median (price|rent)|"
    r"prices? (in|for|at)\b|price of (a|an|the) (flat|apartment|villa|studio|townhouse|unit|home|house)|"
    r"rents? (in|at)\b|how much (is|are|does|for) (a |an |the )?(\w+[- ])?(flat|apartment|villa|studio|"
    r"townhouse|unit|home|house|bed|bedroom|br|rent)\b|rental yield|\byields?\b|\broi\b|return on investment|"
    r"capital (gain|growth|appreciation)|market (value|price|trend)|valuation of|worth buying|good (deal|investment)|"
    r"under ?valued|over ?priced|sold for|last sold|transactions? (in|for)|cheapest (area|flat|apartment|villa)|"
    r"best (area|community|building|developer)|which (area|community|building) (is|has))", re.I)


# words that show the question is about a rule even if it mentions a price or a rent
_RULE_WORDS = set("""fee fees cap caps notice deposit law rule tax charge charges registration register visa loan
mortgage increase raise eviction evict ejari oqood salik dewa tariff toll commission cheque cheques vat
allowed limit landlord tenant renewal renew""".split())


def _norm(text):
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


_WORD = re.compile(r"[a-z0-9]+|[\u0600-\u06ff]+")


def words(text):
    out = []
    for w in _WORD.findall(_norm(text)):
        if w.isascii() and len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            out.append(w[:-1])  # fees -> fee, cheques -> cheque
        out.append(w)
    return out


_TOPIC_AR = {t["id"]: t["title_ar"] for t in tables.EMIRATES["topics"] + tables.EMIRATES["federal_topics"]}


def _doc_record(rec):
    head = " ".join(str(rec.get(k) or "") for k in ("id", "topic", "summary", "title_ar", "summary_ar"))
    head += " " + _TOPIC_AR.get(rec["topic"], "")
    body = " ".join(str(rec.get(k) or "") for k in ("applies_to", "conditions", "note", "law", "article", "unit",
                                                    "formula", "payer", "vat"))
    if isinstance(rec.get("value"), (dict, list)):
        body += " " + json.dumps(rec["value"], ensure_ascii=False)
    body += " " + rec["place"].replace("_", " ")
    return {"kind": "rule", "rec": rec, "title": set(words(rec["title"])), "head": set(words(head)),
            "body": set(words(body)), "place": rec["place"], "weight": 1.0 if rec["status"] == "current" else 0.55}


def _doc_term(t):
    head = " ".join((t["term_en"], t["term_ar"], t["transliteration"], t["also_known_as"], t["id"]))
    return {"kind": "term", "term": t, "title": set(words(t["term_en"] + " " + t["term_ar"])),
            "head": set(words(head)), "body": set(words(t["definition_en"])),
            "place": "dubai", "weight": 0.8}


def _doc_history(i, row):
    return {"kind": "history", "row": row, "no": i, "title": set(),
            "head": set(words("golden visa history " + row["when"])),
            "body": set(words(row["change"])), "place": "dubai",
            "weight": 0.6 if row["source_type"] == "official" else 0.45}


DOCS = ([_doc_record(r) for r in tables.RECORDS] +
        [_doc_term(t) for t in tables.GLOSSARY["terms"]] +
        [_doc_history(i, row) for i, row in enumerate(tables.GOLDEN_VISA_HISTORY["timeline"])])

_DF = {}
for _d in DOCS:
    for _w in _d["title"] | _d["head"] | _d["body"]:
        _DF[_w] = _DF.get(_w, 0) + 1


def _idf(word):
    return math.log(1 + len(DOCS) / _DF[word]) if word in _DF else 0.0


_NAMED = (("abu_dhabi", r"abu ?dhabi|أبو ?ظبي"), ("dubai", r"dubai|دبي"), ("sharjah", r"sharjah|الشارقة"),
          ("ajman", r"ajman|عجمان"), ("umm_al_quwain", r"umm al[ -]?quwain|\buaq\b|أم القيوين"),
          ("ras_al_khaimah", r"ras al[ -]?khaimah|\brak\b|رأس الخيمة"), ("fujairah", r"fujairah|الفجيرة"))


def place_named(query):
    """The one emirate a question names, or None when it names none or several."""
    text = str(query).lower()
    found = [place for place, pattern in _NAMED if re.search(pattern, text)]
    return found[0] if len(found) == 1 else None


def _query_words(query):
    """(word, weight) pairs: the user's own words at full weight, synonyms at half."""
    own = [w for w in words(query) if w not in _STOP and not w.isdigit() and (len(w) > 1 or not w.isascii())]
    out = {w: 1.0 for w in own}
    for w in own:
        for s in _SYNONYMS.get(w, ()):
            out.setdefault(s, 0.5)
    return own, out


def search(query, place=None, limit=6):
    """(hits, verdict): verdict is 'ok', 'prices' or 'none'."""
    own, weights = _query_words(query)
    scored = []
    # a word the tables have never seen counts as the rarest word there is: a question made
    # mostly of such words is about something else. A plural counts once ("fees" and "fee").
    stems = {}
    for w in set(own):
        stem = w[:-1] if (w.isascii() and len(w) > 3 and w.endswith("s") and w[:-1] in set(own)) else w
        stems.setdefault(stem, set()).add(w)
    rarest = math.log(1 + len(DOCS))

    def weight_of(stem):
        forms = stems[stem]
        seen = [_idf(w) for w in forms if w in _DF]
        if seen:
            return max(seen)
        return rarest * (0.5 if any(s in _DF for w in forms for s in _SYNONYMS.get(w, ())) else 1.0)

    full = sum(weight_of(st) for st in stems) or 1.0
    named = None if place else place_named(query)
    for d in DOCS:
        if place and d["place"] != place:
            continue
        score = 0.0
        hit = set()
        for w, wt in weights.items():
            if w in d["title"]:
                score += 4.0 * wt * _idf(w)
            elif w in d["head"]:
                score += 3.0 * wt * _idf(w)
            elif w in d["body"]:
                score += 1.0 * wt * _idf(w)
            else:
                continue
            hit.add(w)
        if score <= 0:
            continue
        matched = 0.0
        for stem, forms in stems.items():
            if forms & hit:
                matched += weight_of(stem)
            elif any(s in hit for w in forms for s in _SYNONYMS.get(w, ())):
                matched += 0.5 * weight_of(stem)
        share = matched / full
        if d["title"] and all(forms & d["title"] for forms in stems.values()):
            score *= 1.6  # every word of the question is in the title
        if named and d["place"] != named:
            score *= 0.8 if d["place"] == "uae" else 0.45  # the question names another emirate
        scored.append((score * d["weight"] * (0.4 + share), share, d))
    scored.sort(key=lambda x: -x[0])
    # a hit must cover a fair share of the question; the rarer the words, the more they count
    good, seen = [], set()
    for s_, share, d in scored:
        key = d["rec"]["ref"] if d["kind"] == "rule" else id(d)
        if share >= 0.5 and s_ >= 4.0 and key not in seen:
            seen.add(key)
            good.append(d)
    if _PRICES.search(query) and not (good and set(own) & _RULE_WORDS):
        return good[:limit], "prices"
    if not good:
        return [], "none"
    return good[:limit], "ok"


def present(doc):
    """A search hit as the tool shows it."""
    if doc["kind"] == "rule":
        from .core import _brief
        out = _brief(doc["rec"])
        out["kind"] = "rule"
        return out
    if doc["kind"] == "term":
        t = doc["term"]
        return {"kind": "glossary term", "id": "dubai-property-glossary:" + t["id"], "title": t["term_en"],
                "arabic": t["term_ar"], "summary": t["definition_en"], "defined_in": t["defined_in"] or None,
                "source": {"title": t["source_ar"], "url": t["source_ar_url"]},
                "taza_page": t["taza_url"] or tables.PAGE_SOURCES, "next": "glossary_lookup"}
    row = doc["row"]
    return {"kind": "golden visa history (%s source)" % row["source_type"], "id": "dubai-golden-visa-line:%d" % doc["no"],
            "title": row["when"], "summary": row["change"], "checked": row["checked"],
            "source": {"title": row["source_type"], "url": row["urls"][0] if row["urls"] else None},
            "taza_page": tables.PAGE_GOLDEN_VISA, "next": "golden_visa_property"}


def glossary(term, limit=5):
    """Glossary terms matching a word or phrase in English, Arabic or transliteration."""
    q = _norm(term).strip()
    qw = set(words(term)) - _STOP
    scored = []
    for t in tables.GLOSSARY["terms"]:
        names = [t["term_en"], t["term_ar"], t["transliteration"], t["id"].replace("-", " ")] + \
                [a for a in t["also_known_as"].split(";") if a]
        normed = [_norm(n) for n in names]
        score = 0.0
        if q in normed or q == t["id"]:
            score = 100
        elif any(re.search(r"(^|[\s(])%s($|[\s)])" % re.escape(q), n) for n in normed):
            score = 60
        elif any(q in n for n in normed) and len(q) >= 3:
            score = 40
        else:
            head = set(words(" ".join(names)))
            both = qw & head
            if qw and len(both) == len(qw):
                score = 30
            elif both and len(both) * 2 >= len(qw):
                score = 10 + len(both)
        if score:
            scored.append((score, -len(t["term_en"]), t))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [t for _, _, t in scored[:limit]]
