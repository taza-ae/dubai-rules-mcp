"""Word search over the bundled records, with a firm "not in the tables" answer.

Small on purpose: a few hundred short records need no index library. A query is
split into words, common words are dropped, a handful of everyday synonyms are
added, and each record is scored by the rarity of the words it shares with the
query. Two things are settled before any scoring: a question about prices, the service
charge of a building or a tax is recognised and turned away, because the tables hold
none of that; and the everyday name of a main Dubai rule ("DLD fee", "رسوم نقل الملكية")
goes straight to that rule.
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
    r"capital (gains?|growth|appreciation)\b(?! tax)|market (value|price|trend)|valuation of|worth buying|good (deal|investment)|"
    r"under ?valued|over ?priced|sold for|last sold|transactions? (in|for)|cheapest (area|flat|apartment|villa)|"
    r"best (area|community|building|developer)|which (area|community|building) (is|has))", re.I)


# "per square foot" is never a question about a rule, whatever other words stand beside it
_PER_AREA = re.compile(r"\bper sq|\bper square|\bpsf\b|/ ?sq|sqft price", re.I)
_SERVICE_CHARGE = re.compile(r"service charges?|رسوم الخدمات", re.I)
_SERVICE_CHARGE_OF = re.compile(r"\bhow much\b|\baverage\b|\b(in|at|for|of) (?!(a |an |the )?(dubai|property|law|home|flat|"
                                r"apartment|villa|building|owner|tenant|landlord)s?\b)\w|\bper sq|\bpsf\b|كم ", re.I)
# taxes the tables do not hold; "VAT" is held only as the VAT on some fees, bills and tolls
_TAX = re.compile(r"\b(tax|taxes|taxation|taxable)\b|ضريب|ضرائب", re.I)
_VAT = re.compile(r"\bvat\b|value.added tax|القيمة المضافة", re.I)
_VAT_HELD = re.compile(r"dewa|electric|water|bill|salik|toll|trustee|registration|ejari|commission|agen|broker|parking|"
                       r"first cheque|\brate\b|كهرباء|مياه|سالك", re.I)

# the everyday names of the main Dubai rules -> the record to put first
_KNOWN = [(re.compile(p, re.I), ref) for p, ref in (
    (r"\bdld (registration |transfer |sale )?fees?\b|\bland department('s)? (registration |transfer )?fees?\b|"
     r"\btransfer fees?\b|\bstamp duty\b|property registration fees?|"
     r"(رسوم|رسم) (نقل|تسجيل) (الملكيه|ملكيه|العقار|عقار|البيع|بيع)|رسوم (دائره )?(الاراضي|الطابو)|"
     r"(رسوم|رسم) (التسجيل|تسجيل)( في دبي)?$", "dubai-property-rules:dld.transfer_fee"),
    (r"mortgage registration|(رسوم|رسم) (تسجيل )?(الرهن|رهن)", "dubai-property-rules:dld.mortgage_registration_fee"),
    (r"\boqood\b", "dubai-property-rules:dld.oqood_fee"),
    (r"\bejari\b.*\b(fee|cost|price)|\b(fee|cost).*\bejari\b|(رسوم|رسم) (تسجيل )?(ايجاري|عقد الايجار)",
     "dubai-property-rules:ejari.registration_fee"),
    (r"(rent|lease).*(increase|raise|hike|rise)|(increase|raise|hike).*\brent\b|(زياده|رفع|ارتفاع) (الايجار|ايجار|القيمه الايجاريه)",
     "dubai-property-rules:rent.increase_cap"),
    (r"\bevict|اخلاء", "dubai-property-rules:rent.eviction_notice"),
    (r"golden visa|golden residen|(التاشيره|تاشيره|الاقامه|اقامه) (الذهبيه|ذهبيه)", "dubai-property-rules:golden_visa.property_threshold"),
    (r"down ?payment|\bltv\b|loan.to.value|الدفعه الاولى|الدفعه المقدمه", "dubai-property-rules:cbuae.ltv"),
    (r"housing fee|(رسوم|رسم) (السكن|سكن)", "dubai-home-running-costs:dm.housing_fee"),
    (r"(security )?deposit.*(rent|landlord|tenan)|تامين (المالك|الايجار|السكن)", "dubai-move-in-costs:deposit.security"),
)]

# the same subject in the table of the seven emirates, when the question names another one
_TOPIC_OF = {"dld.transfer_fee": "fee.sale_registration", "dld.mortgage_registration_fee": "fee.mortgage_registration",
             "rent.increase_cap": "rent.increase", "rent.eviction_notice": "rent.eviction_notice",
             "ejari.registration_fee": "rent.registration"}

# Arabic words of a question -> the words the English records use
_ARABIC = {
    "نقل": ["transfer"], "ملكيه": ["ownership", "sale"], "تملك": ["own", "ownership"], "تسجيل": ["registration"],
    "رسوم": ["fee"], "رسم": ["fee"], "بيع": ["sale"], "شراء": ["purchase", "sale"], "رهن": ["mortgage"],
    "قرض": ["mortgage", "loan"], "تمويل": ["mortgage", "loan"], "ايجار": ["rent", "lease"], "زياده": ["increase"],
    "رفع": ["increase"], "ارتفاع": ["increase"], "اخلاء": ["eviction"], "اخطار": ["notice"], "اشعار": ["notice"],
    "تاشيره": ["visa", "golden"], "اقامه": ["residence", "golden"], "ذهبيه": ["golden"], "كهرباء": ["electricity"],
    "مياه": ["water"], "ماء": ["water"], "سالك": ["salik"], "تعرفه": ["tariff"], "مواقف": ["parking"], "موقف": ["parking"],
    "تامين": ["deposit", "security"], "عموله": ["commission"], "وسيط": ["broker"], "وساطه": ["commission", "broker"],
    "مستاجر": ["tenant", "tenancy"], "مؤجر": ["landlord"], "مالك": ["landlord", "owner"], "اجانب": ["foreigners", "expatriate"],
    "اجنبي": ["foreigners", "expatriate"], "نزاع": ["disputes"], "منازعات": ["disputes"], "ايجاري": ["ejari"],
    "شيك": ["cheque"], "شيكات": ["cheque"], "صرف": ["sewerage"], "تبريد": ["cooling"], "سكن": ["housing"], "عقد": ["contract"],
    "ضريبه": ["vat"],
}
_ARABIC_STOP = set("كم ما ماذا هل هي هو في فى على علي من الى عن كيف متى اين او و مع هذا هذه دبي دبى الامارات امارات درهم "
                   "التي الذي يجب يمكن لي انا عند كل اماره عقار عقارات".split())

# words that show the question is about a rule even if it mentions a price or a rent
_RULE_WORDS = set("""fee fees cap caps notice deposit law rule tax charge charges registration register visa loan
mortgage increase raise eviction evict ejari oqood salik dewa tariff toll commission cheque cheques vat
allowed limit landlord tenant renewal renew""".split())


def _norm(text):
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


_WORD = re.compile(r"[a-z0-9]+|[\u0600-\u06ff]+")


def arabic(word):
    """One spelling for an Arabic word: hamza, final ya and ta marbuta evened out, the article and a
    joined 'li-' or 'bi-' taken off. Used for matching only, never for display."""
    w = word.replace("\u0640", "").replace("ة", "ه").replace("ى", "ي")
    for prefix in ("وال", "بال", "لل", "ال"):
        if w.startswith(prefix) and len(w) - len(prefix) >= 3:
            return w[len(prefix):]
    return w


def _plain_arabic(text):
    """The text with the same evening-out but the article left on, for the phrases in _KNOWN."""
    return _norm(text).replace("ة", "ه").replace("؟", "").strip()


def words(text):
    out = []
    for w in _WORD.findall(_norm(text)):
        if not w.isascii():
            out.append(arabic(w))
            continue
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

_BY_REF = {}
for _d in DOCS:
    if _d["kind"] == "rule":
        _BY_REF.setdefault(_d["rec"]["ref"], _d)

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


_ARABIC_NAMES = {arabic(_norm(w)) for w in _ARABIC_STOP}


def _also(word):
    """Every other word a query word may match by."""
    return tuple(_SYNONYMS.get(word, ())) + tuple(_ARABIC.get(word, ()))


def _known(query, place, named):
    """The main rule a question calls by its everyday name, in Dubai or the emirate it names; or None."""
    text = _plain_arabic(query)
    where = place or named or "dubai"
    for pattern, ref in _KNOWN:
        if pattern.search(text):
            if where not in ("dubai", "uae"):
                topic = _TOPIC_OF.get(ref.split(":")[1])
                return _BY_REF.get("uae-emirates-property-rules:%s.%s" % (where, topic))
            return _BY_REF[ref] if not place or _BY_REF[ref]["place"] == place else None
    return None


def _refused(query):
    """(verdict, ids of the closest records) for a subject the tables do not hold, or None."""
    if _SERVICE_CHARGE.search(query):
        if _SERVICE_CHARGE_OF.search(query) and not re.search(r"dewa|meter|electric|water", query, re.I):
            return "service_charge", ("service-charge", "service-charge-index")
        return None
    if _VAT.search(query):
        return None if _VAT_HELD.search(query) or not _VAT_ON.search(query) else ("tax", _VAT_LINES)
    if _TAX.search(query):
        if re.search(r"propert|real estate|council|municip|عقار", query, re.I) and not re.search(r"capital|gain|income|corporate", query, re.I):
            return "tax", ("dubai-property-rules:dld.transfer_fee", "dubai-home-running-costs:dm.housing_fee")
        return "tax", ()
    if _PER_AREA.search(query):
        return "prices", ()
    return None


_VAT_ON = re.compile(r"\bvat\b.*\b(on|for)\b|commercial|residential|property|rent|sale|off.plan|عقار|ايجار|إيجار", re.I)
_VAT_LINES = ("dubai-property-rules:uae.vat_rate", "dubai-home-running-costs:dewa.vat", "dubai-home-running-costs:salik.vat")


def _doc_by_id(ref):
    return _BY_REF.get(ref) or next(d for d in DOCS if d["kind"] == "term" and d["term"]["id"] == ref)


def _query_words(query):
    """(word, weight) pairs: the user's own words at full weight, synonyms at half."""
    own = [w for w in words(query) if w not in _STOP and w not in _ARABIC_NAMES and not w.isdigit()
           and (len(w) > 1 or not w.isascii())]
    out = {w: 1.0 for w in own}
    for w in own:
        for s in _ARABIC.get(w, ()):
            out.setdefault(s, 0.8)
        for s in _SYNONYMS.get(w, ()):
            out.setdefault(s, 0.5)
    return own, out


def search(query, place=None, limit=6):
    """(hits, verdict): verdict is 'ok', 'none', or the subject turned away: 'prices', 'service_charge', 'tax'.

    With a verdict other than 'ok', hits are the closest records, not an answer.
    """
    refused = _refused(query)
    if refused:
        return [_doc_by_id(ref) for ref in refused[1]][:limit], refused[0]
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
        return rarest * (0.5 if any(s in _DF for w in forms for s in _also(w)) else 1.0)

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
            elif any(s in hit for w in forms for s in _also(w)):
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
    if re.fullmatch(r"(what (is|are) )?(a |an |the )?service charges?( in dubai)?\??", query.strip(), re.I):
        good = [_doc_by_id("service-charge"), _doc_by_id("service-charge-index")]
    first = _known(query, place, named)
    if first:
        good = [first] + [d for d in good if d is not first]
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
