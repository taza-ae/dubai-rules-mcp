"""The tools as plain functions: arguments in, one dictionary out.

No protocol code here, so every tool can be tested by calling it. Each result has the
same frame: the answer, the rule records it rests on (with their official sources and
the date each was checked), the table it came from, the credit line and the matching
taza.ae page. A question the tables do not cover gets `found: false` and a plain
statement of what the server does cover.
"""
import datetime
import decimal
import json

import makani as _makani
from makani import address as _address

from . import search as _search
from . import tables
from ._upstream import dubai_home_running_costs as running
from ._upstream import dubai_move_in_costs as move_in
from ._upstream import dubai_property_rules as rules
from ._upstream import rent_cheques as cheques

NOT_ADVICE = ("Information from public official sources, not legal, financial or tax advice. "
              "The authority's own page prevails.")
SCOPE = ("Rules, fees, running costs and addresses from Taza's cited tables. "
         "No deal prices, no rents, no yields and no building data.")
PRICES_ELSEWHERE = ("Deal prices and rents are not part of this server. For Dubai homes they are on the free "
                    "map at https://taza.ae; the official register is the Dubai Land Department's.")
CHEQUE_SOURCES = tables._load("rent_cheque_sources.json")


def _credit(table):
    licence = "MIT" if table == "makani" else "CC BY 4.0"
    return "Source: Taza (https://taza.ae), %s, %s" % (table, licence)


def _clean(rec):
    return {k: v for k, v in rec.items() if k != "ref"}


def _short(rec, drop=()):
    """A record cut down to what an answer must carry: the rule, its law and the first source."""
    out = {k: rec[k] for k in ("id", "title", "place", "status", "summary", "value", "unit", "law", "article",
                               "effective_from", "checked") if rec.get(k) not in (None, "") and k not in drop}
    out["sources"] = [{k: s[k] for k in ("title", "url", "where") if s.get(k)} for s in rec["sources"][:1]]
    if len(rec["sources"]) > 1:
        out["more_sources"] = len(rec["sources"]) - 1
    if rec.get("note"):
        out["has_note"] = True
    out["taza_page"] = rec["taza_page"]
    return out


SHORT_NOTE = ("Records are shortened here. For a record's full text, all its sources and its note (marked "
              "'has_note'), call get_rule with the table name and its id, for example '%s', or repeat this call "
              "with detail='full'.")


def _undated(records, on):
    """A note naming the rules whose source gives no start date, when the question is about a past day."""
    ids = [r["id"] for r in records if tables.undated_on(r, on)]
    if not ids:
        return None
    return ("The sources of these rules give no start date, so the tables do not say whether they already "
            "applied on %s: %s. Say so when you answer about that day." % (on, ", ".join(ids)))


def _frame(table, answer, records=(), page=None, sources=None, date_checked=None, basis=None, notes=(),
           short=False, drop=()):
    """The common shape of every answer."""
    info = tables.table_info(table)
    dates = sorted(r["checked"] for r in records if r.get("checked"))
    out = {"found": True, "answer": answer}
    if records:
        out["rules"] = [_short(r, drop) if short else _clean(r) for r in records]
        if short:
            notes = list(notes) + [SHORT_NOTE % records[0]["ref"]]
    if sources:
        out["sources"] = sources
    if date_checked:
        out["date_checked"] = date_checked
        out["date_checked_basis"] = basis or "date the table's sources were read"
    elif dates:
        out["date_checked"] = dates[0]
        out["date_checked_basis"] = ("earliest check date among the rules cited"
                                     if dates[0] != dates[-1] else "check date of the rules cited")
    else:
        out["date_checked"] = info["released"]
        out["date_checked_basis"] = "release date of the table (it carries no per-record date)"
    if notes:
        out["notes"] = [n for n in notes if n]
    out["table"] = info
    out["credit"] = _credit(table)
    out["taza_page"] = page or (records[0]["taza_page"] if records else tables.PAGE_HOME)
    out["not_advice"] = NOT_ADVICE
    return out


def _outside(reason, closest=None, hint=None):
    """The answer to a question the tables do not cover."""
    out = {"found": False, "reason": reason, "scope": SCOPE,
           "what_to_do": "Tell the user this is outside the server's tables. Do not fill the gap from memory "
                         "as if it came from here.",
           "covered": [{"table": t, "about": about} for t, about in tables.TABLES.items()]}
    if hint:
        out["hint"] = hint
    if closest:
        out["closest"] = closest
    out["credit"] = "Source: Taza (https://taza.ae), dubai-rules-mcp"
    out["taza_page"] = tables.PAGE_HOME
    return out


def _bad_input(message, **extra):
    out = {"found": False, "reason": "The input cannot be used: " + message, "scope": SCOPE}
    out.update(extra)
    return out


def _brief(rec):
    """A record cut down for a list: enough to choose from and to cite."""
    out = {"id": rec["ref"], "title": rec["title"], "place": rec["place"], "status": rec["status"]}
    if rec.get("summary"):
        out["summary"] = rec["summary"]
    for k in ("value", "unit", "effective_from", "effective_to", "law", "checked"):
        if rec.get(k) not in (None, ""):
            out[k] = rec[k]
    if rec["sources"]:
        s = rec["sources"][0]
        out["source"] = {"title": s["title"], "url": s["url"], "where": s.get("where")}
    out["taza_page"] = rec["taza_page"]
    return out


# --------------------------------------------------------------------------
# What the server holds
# --------------------------------------------------------------------------
def coverage():
    """Tables, counts and topics; also what is left out."""
    counts = {}
    for r in tables.RECORDS:
        counts[r["table"]] = counts.get(r["table"], 0) + 1
    counts["dubai-property-glossary"] = len(tables.GLOSSARY["terms"])
    counts["dubai-golden-visa-line"] = len(tables.GOLDEN_VISA_HISTORY["timeline"])
    held = []
    for t in tables.TABLES:
        info = tables.table_info(t)
        if t in counts:
            info["records"] = counts[t]
        info["credit"] = _credit(t)
        held.append(info)
    places = [{"id": e["id"], "name": e["name_en"], "name_ar": e["name_ar"], "iso": e["iso"]}
              for e in tables.EMIRATES["emirates"]]
    topics = [{"id": t["id"], "question": t.get("question_en") or t["title_en"]} for t in tables.EMIRATES["topics"]]
    return {
        "found": True,
        "answer": {
            "scope": SCOPE,
            "tables": held,
            "emirates": places,
            "seven_emirates_topics": topics,
            "dubai_topics": sorted({r["topic"] for r in tables.RECORDS if r["place"] == "dubai"}),
            "official_sources_cited": len({s["url"] for s in tables.all_sources() if s["url"]}),
            "not_held": ["deal prices and price per square foot", "rents and rent indices", "yields",
                         "buildings, projects and developers", "area boundaries", "service charges of a building",
                         "visa, company and tax rules outside property"],
            "prices": PRICES_ELSEWHERE,
        },
        "date_checked": min(r["checked"] for r in tables.RECORDS if r.get("checked")),
        "date_checked_basis": "earliest check date among all records; each record carries its own",
        "credit": "Source: Taza (https://taza.ae), dubai-rules-mcp, CC BY 4.0",
        "taza_page": "https://taza.ae/open-data/",
        "not_advice": NOT_ADVICE,
    }


def search_rules(query, place=None, limit=6):
    """Free-text search over every record, glossary term and Golden Visa history row."""
    query = (query or "").strip()
    if not query:
        return _bad_input("the query is empty")
    if place and place not in _search.PLACES:
        return _bad_input("unknown place %r" % place, places=sorted(_search.PLACES))
    limit = max(1, min(int(limit), 15))
    hits, verdict = _search.search(query, place=place, limit=limit)
    closest = [_search.present(h) for h in hits[:3]] or None
    if verdict == "prices":
        return _outside("The question asks for prices, rents, yields or a judgement on a deal.",
                        closest=closest, hint=PRICES_ELSEWHERE)
    if verdict == "service_charge":
        return _outside("The question asks for the service charge of a building or an area, in dirhams. The tables hold "
                        "no building data.", closest=closest,
                        hint="The approved charge of each building is in the Dubai Land Department's Service Charge "
                             "Index. What a service charge is and which law sets it: glossary_lookup.")
    if verdict == "tax":
        return _outside("The question is about a tax the tables do not cover. They hold registration fees, municipal "
                        "fees and the VAT on some of those fees, not tax law.", closest=closest,
                        hint="For UAE taxes the official sources are the Ministry of Finance (https://mof.gov.ae) and "
                             "the Federal Tax Authority (https://tax.gov.ae).")
    if not hits:
        return _outside("No record in the tables matches %r closely enough." % query,
                        hint="Try the name of the fee or rule, or call coverage to see the topics.")
    results = [_search.present(h) for h in hits]
    dates = sorted(r["checked"] for r in results if r.get("checked"))
    out = {"found": True, "answer": {"query": query, "results": results,
                                     "next": "Call get_rule with a result's id for the full record and all its sources."}}
    if dates:
        out["date_checked"] = dates[0]
        out["date_checked_basis"] = "earliest check date among the results"
    out["credit"] = "Source: Taza (https://taza.ae), dubai-rules-mcp, CC BY 4.0"
    out["taza_page"] = results[0].get("taza_page") or tables.PAGE_HOME
    out["not_advice"] = NOT_ADVICE
    return out


def get_rule(rule_id, on=None):
    """One rule by id, with every source. `on` picks the version in force on a date."""
    rule_id = (rule_id or "").strip()
    if on and not _is_date(on):
        return _bad_input("'on' must be a date as YYYY-MM-DD")
    hits = tables.find(rule_id, on)
    if not hits:
        if tables.find(rule_id):
            return _outside("No version of %s was in force on %s." % (rule_id, on),
                            closest=[_brief(r) for r in tables.find(rule_id)])
        near, _ = _search.search(rule_id.replace(".", " ").replace("_", " ").replace(":", " "), limit=4)
        return _outside("There is no rule with the id %r." % rule_id,
                        closest=[_search.present(h) for h in near] or None,
                        hint="Ids come from search_rules, emirate_property_rules or coverage.")
    table = hits[0]["table"]
    same = [r for r in hits if r["table"] == table]
    others = [r for r in hits if r["table"] != table]
    answer = {"id": hits[0]["ref"], "title": hits[0]["title"], "versions": len(same)}
    if on:
        answer["on"] = on
    notes = []
    if len(same) > 1:
        notes.append("This rule has %d versions; the first in 'rules' is the one in force today." % len(same))
    notes.append(_undated(same, on))
    if others:
        answer["same_id_in_other_tables"] = [_brief(r) for r in others]
    return _frame(table, answer, same, notes=notes)


def _is_date(text):
    try:
        datetime.date.fromisoformat(text)
        return len(text) == 10
    except (TypeError, ValueError):
        return False


def _checked_on(on):
    if on and not _is_date(on):
        raise ValueError("'on' must be a date as YYYY-MM-DD")
    return on


# --------------------------------------------------------------------------
# Buying
# --------------------------------------------------------------------------
def dubai_purchase_costs(price, loan=0, off_plan=False, property_kind="apartment_or_villa",
                         mortgage_same_day=True, on=None):
    """Government and trustee fees for registering a purchase in Dubai."""
    try:
        res = rules.purchase_costs(price, loan=loan, off_plan=off_plan, property_kind=property_kind,
                                   mortgage_same_day=mortgage_same_day, on=_checked_on(on))
    except (ValueError, KeyError) as e:
        return _bad_input(str(e).strip("'\""), property_kinds=["apartment_or_villa", "land_unified_map", "land_outside_dm"])
    ids = list(dict.fromkeys([l["rule"] for l in res["lines"]] + ["uae.vat_rate"]))
    recs = tables.by_ids("dubai-property-rules", ids, on)
    answer = {"price": price, "loan": loan, "off_plan": off_plan, "lines": res["lines"], "total_fees": res["total"],
              "share_of_price_pct": round(res["total"] / price * 100, 3)}
    notes = ["The transfer (or Oqood) fee is shown in full. The rule's 'payer' field says who owes it by law; "
             "the sale contract may split it differently.",
             "Not included: agency commission, bank and valuation fees, developer charges. They are set by "
             "contract, not by the rules in this table."]
    if loan > price:
        notes.insert(0, "The loan is larger than the price. The fees are worked out as asked, but no UAE bank may "
                        "lend that much on a home: see uae_mortgage_limits. Check the figures with the user.")
    notes.append(_undated(recs, on))
    return _frame("dubai-property-rules", answer, recs, page=tables.PAGE_BUY_COSTS, notes=notes)


_LOAN_CAPS = ("cbuae.ltv", "cbuae.tenor_max", "cbuae.max_age_at_last_payment", "cbuae.dbr_max",
              "cbuae.dbr_stress_test", "cbuae.income_multiple_max", "cbuae.interest_only_max",
              "cbuae.down_payment_source", "cbuae.early_settlement_fee_cap", "cbuae.home_loan_fee_caps")


DETAIL = ("short", "full")


def _bad_detail(detail):
    return None if detail in DETAIL else _bad_input("detail must be 'short' or 'full'")


def uae_mortgage_limits(price, buyer="expatriate", first_home=True, off_plan=False, on=None, detail="short"):
    """The largest home loan the Central Bank's caps allow, and the other caps on a mortgage."""
    if _bad_detail(detail):
        return _bad_detail(detail)
    try:
        res = rules.max_loan(price, buyer=buyer, first_home=first_home, off_plan=off_plan, on=_checked_on(on))
    except (ValueError, KeyError) as e:
        return _bad_input(str(e).strip("'\""), buyers=["expatriate", "uae_national"])
    recs = tables.by_ids("dubai-property-rules", _LOAN_CAPS, on)
    other = [{"id": r["id"], "title": r["title"], "value": r.get("value"), "unit": r.get("unit")}
             for r in recs if r["id"] != "cbuae.ltv"]
    answer = {"price": price, "buyer": buyer, "first_home": first_home, "off_plan": off_plan,
              "max_loan_to_value": res["ltv"], "max_loan": res["max_loan"],
              "min_down_payment": res["min_down_payment"], "other_caps": other}
    notes = [res["note"], "These are federal caps of the Central Bank of the UAE: they bind banks in all seven "
                          "emirates. A bank may lend less. Fees on top of the down payment: dubai_purchase_costs.",
             _undated(recs, on)]
    if detail == "short":  # the other caps are already in the answer with their values
        recs = [r for r in recs if r["id"] == "cbuae.ltv"]
    return _frame("dubai-property-rules", answer, recs, page=tables.PAGE_BUY, notes=notes)


def _history_short(row):
    return {"when": row["when"], "source_type": row["source_type"], "change": row["change"],
            "url": row["urls"][0] if row["urls"] else None}


def golden_visa_property(total_value=None, own_share_value=None, on=None, detail="short"):
    """The Golden Visa rule for property owners in Dubai, its fees, its history and its open points."""
    if _bad_detail(detail):
        return _bad_detail(detail)
    try:
        _checked_on(on)
    except ValueError as e:
        return _bad_input(str(e))
    recs = tables.by_ids("dubai-property-rules", ("golden_visa.property_threshold", "golden_visa.validity",
                                                  "golden_visa.fees"), on)
    recs += tables.find("uae-emirates-property-rules:uae.golden_visa_property")[:1]
    h = tables.GOLDEN_VISA_HISTORY
    notes = []
    past = tables.undated_on(recs[0], on)
    if past:
        # the pages state today's rule without a start date: on an earlier day it may not have applied,
        # and did not before the changes listed in the history
        answer = {"on": on, "rule_on_that_date": "not held",
                  "why": "The tables hold the rule as read on %s. Its official pages give no start date, so it cannot "
                         "be applied to %s." % (recs[0]["checked"], on),
                  "use_instead": "The history below: find the last official row dated on or before that day, and say "
                                 "what kind of source it rests on.",
                  "rule_as_checked": {"checked": recs[0]["checked"], "threshold_aed": recs[0]["value"],
                                      "validity_years": recs[1]["value"], "fees_aed": recs[2]["value"]}}
        if total_value is not None or own_share_value is not None:
            answer["check"] = {"eligible": None, "means": "Not worked out: the threshold in force on %s is not held." % on}
    else:
        answer = {"threshold_aed": recs[0]["value"], "validity_years": recs[1]["value"], "fees_aed": recs[2]["value"]}
        counted = total_value if total_value is not None else own_share_value
        if counted is not None:
            try:
                answer["check"] = rules.golden_visa_eligible(counted, own_share_value, on=on)
            except (ValueError, KeyError) as e:
                return _bad_input(str(e).strip("'\""))
            answer["check"]["means"] = ("The value counted reaches the threshold. The other conditions in the rule "
                                        "still apply." if answer["check"]["eligible"]
                                        else "The value counted is below the threshold.")
    full = detail == "full"
    answer["history"] = h["timeline"] if full else [_history_short(r) for r in h["timeline"]]
    answer["not_confirmed_by_an_official_source"] = (
        h["not_confirmed"] if full else [p["point"] for p in h["not_confirmed"]])
    notes += ["History rows marked 'press' rest on newspapers or law firms, not on an official text; "
              "they are kept apart from the official ones on purpose.",
              "Official pages disagree on some points (see the notes of each rule). Where they do, ask the "
              "Dubai Land Department or GDRFA Dubai which applies to the case."]
    if not full:
        recs = recs[:3]
        notes.append("Shortened: detail='full' adds the federal record, every link of the history and the detail "
                     "of the unconfirmed points.")
    return _frame("dubai-property-rules", answer, recs, page=tables.PAGE_GOLDEN_VISA, notes=notes)


# --------------------------------------------------------------------------
# The seven emirates
# --------------------------------------------------------------------------
def _emirate(text):
    e = _address.emirate(str(text or ""))
    if e:
        for row in tables.EMIRATES["emirates"]:
            if row["iso"] == e["code"]:
                return row["id"]
    key = str(text or "").strip().lower().replace(" ", "_").replace("-", "_")
    if key in ("uae", "federal", "united_arab_emirates"):
        return "uae"
    return key if any(r["id"] == key for r in tables.EMIRATES["emirates"]) else None


def _topic_ids():
    return [t["id"] for t in tables.EMIRATES["topics"]]


def emirate_property_rules(emirate, topic=None, include_replaced=False, detail=None):
    """The property rules of one emirate (or the federal ones), by topic.

    Full records for one topic, short ones for a whole emirate, unless `detail` says otherwise.
    """
    detail = detail or ("full" if topic else "short")
    if _bad_detail(detail):
        return _bad_detail(detail)
    place = _emirate(emirate)
    if not place:
        return _bad_input("unknown emirate %r" % emirate,
                          emirates=[e["id"] for e in tables.EMIRATES["emirates"]] + ["uae"])
    if topic and topic not in _topic_ids() and not topic.startswith("fed."):
        return _bad_input("unknown topic %r" % topic, topics=_topic_ids())
    recs = [r for r in tables.RECORDS if r["table"] == "uae-emirates-property-rules" and r["place"] == place
            and (not topic or r["topic"] == topic) and (include_replaced or r["status"] != "replaced")]
    if not recs:
        return _outside("The table has no record for %s on %s." % (place, topic))
    gaps = [r["id"] for r in recs if r["status"] == "gap"]
    answer = {"emirate": place, "topic": topic, "records": len(recs),
              "summaries": [{"id": r["id"], "topic": r["topic"], "status": r["status"], "summary": r["summary"]}
                            for r in recs]}
    short = detail == "short"
    notes = []
    if gaps:
        notes.append("Status 'gap' means no readable official source was found for that point: %s. "
                     "Say so instead of guessing." % ", ".join(gaps))
    if place != "dubai":
        notes.append("Dubai's rules do not carry over to other emirates. Each emirate sets its own.")
    # in the short form the summary is already above
    return _frame("uae-emirates-property-rules", answer, recs, notes=notes, short=short,
                  drop=("summary", "place", "value", "unit") if short else ())


def compare_emirates(topic, detail="short"):
    """One topic across the seven emirates."""
    if _bad_detail(detail):
        return _bad_detail(detail)
    if topic not in _topic_ids():
        return _bad_input("unknown topic %r" % topic, topics=[{"id": t["id"], "question": t["question_en"]}
                                                               for t in tables.EMIRATES["topics"]])
    recs = [r for r in tables.RECORDS if r["table"] == "uae-emirates-property-rules" and r["topic"] == topic
            and r["status"] != "replaced"]
    order = [e["id"] for e in tables.EMIRATES["emirates"]]
    recs.sort(key=lambda r: order.index(r["place"]))
    question = next(t["question_en"] for t in tables.EMIRATES["topics"] if t["id"] == topic)
    answer = {"topic": topic, "question": question,
              "by_emirate": [{"emirate": r["place"], "status": r["status"], "summary": r["summary"],
                              "law": r.get("law"), "effective_from": r.get("effective_from")} for r in recs]}
    notes = ["Status 'gap' means no readable official source was found; it does not mean there is no rule."]
    short = detail == "short"
    return _frame("uae-emirates-property-rules", answer, recs, notes=notes, short=short,
                  drop=("summary", "place", "status", "value", "unit", "law", "effective_from", "title") if short else ())


# --------------------------------------------------------------------------
# Renting
# --------------------------------------------------------------------------
def dubai_rent_increase_cap(current_rent, index_average, on=None):
    """The highest rent a Dubai landlord may ask at renewal under Decree 43 of 2013."""
    try:
        res = rules.max_rent_increase(current_rent, index_average, on=_checked_on(on))
    except (ValueError, KeyError) as e:
        return _bad_input(str(e).strip("'\""))
    recs = tables.by_ids("dubai-property-rules", ("rent.increase_cap", "rent.change_notice"), on)
    answer = {"current_rent": current_rent, "index_average": index_average,
              "gap_below_average_pct": res["gap_pct"], "max_increase_pct": res["max_increase_pct"],
              "max_new_rent": res["max_new_rent"]}
    notes = ["index_average is the average rent of similar units from the official DLD Rental Index calculator. "
             "This server does not hold or estimate it: the user reads it there and passes it in.",
             "The notice needed before changing the rent is in the rule rent.change_notice, included below.",
             _undated(recs, on)]
    return _frame("dubai-property-rules", answer, recs, page=tables.PAGE_RENT, notes=notes)


def dubai_move_in_costs(annual_rent, home="flat", furnished=False, cheques_count=4, broker=True,
                        commission_rate=0.05, deposit_rate=None, ejari="online", meter="small", on=None):
    """Every payment before the keys of a rented home in Dubai."""
    try:
        res = move_in.move_in_costs(annual_rent, home=home, furnished=furnished, cheques=cheques_count,
                                    broker=broker, commission_rate=commission_rate, deposit_rate=deposit_rate,
                                    ejari=ejari, meter=meter, on=_checked_on(on))
    except (ValueError, KeyError, TypeError) as e:
        return _bad_input(str(e).strip("'\""))
    ids = list(dict.fromkeys([i["id"] for i in res["items"]] +
                             ["dm.housing_fee", "ejari.renewal", "dewa.move_out_fee", "rdc.money_claim_fee"]))
    recs = tables.by_ids("dubai-move-in-costs", ids, on)
    custom = [r["id"] for r in recs if r.get("basis") in ("custom", "contract") or r.get("negotiable")]
    answer = {k: res[k] for k in ("items", "before_keys", "housing_fee_monthly", "year_one", "year_two", "move_out")}
    answer["inputs"] = {k: v for k, v in res["inputs"].items() if k not in ("extras", "renewal_increase_pct",
                                                                            "renewal_commission_rate")}
    notes = ["'returned' is money held as a deposit and due back; 'spent' is gone; 'rent' is rent paid ahead.",
             "Set by custom or by the contract, not by law: %s. Each record says which." % ", ".join(custom)
             if custom else None,
             "Not included: district cooling, gas and internet deposits and a building's move-in permit, "
             "which the providers quote case by case (records cooling.account, gas.account, internet.setup, "
             "building.move_in_permit).", _undated(recs, on)]
    return _frame("dubai-move-in-costs", answer, recs, page=tables.PAGE_HOME, notes=notes)


def _dirhams(amount):
    """An amount as the exact text the cheque calculator asks for.

    JSON has one number type, so 100000 may arrive as 100000.0; the calculator refuses floats
    because 0.1 + 0.2 is not 0.3. The shortest text of the number is what the user typed.
    """
    if amount is None or isinstance(amount, (bool, str)):
        return amount
    try:
        text = format(decimal.Decimal(str(amount)), "f")
    except decimal.InvalidOperation:
        raise ValueError("not an amount: %r" % amount)
    whole, _, fils = text.partition(".")
    return whole + ("." + fils if fils.strip("0") else "")


def rent_cheque_schedule(rent, start, cheques_count=4, term_months=12, weekend="keep", deposit=None):
    """Dates and amounts of the rent cheques of a tenancy, with the amounts in words."""
    try:
        res = cheques.schedule(_dirhams(rent), start, cheques=cheques_count, term_months=term_months,
                               weekend=weekend, deposit=_dirhams(deposit))
    except (ValueError, TypeError) as e:
        return _bad_input(str(e), weekend_options=["keep", "next", "previous"])
    notes = ["Dubai's tenancy law leaves rent dates to the contract and sets no number of cheques (Law No. 26 "
             "of 2007, Art. 12). This is the arithmetic of an agreed schedule.",
             "The Arabic amounts follow the grammar references of the table and have not yet been reviewed "
             "by a native speaker; check them before writing a cheque."]
    return _frame("dubai-rent-cheques", res, sources=CHEQUE_SOURCES["official"],
                  date_checked=CHEQUE_SOURCES["read_on"], page=tables.PAGE_RENT, notes=notes)


def aed_amount_in_words(amount):
    """A dirham amount in English and Arabic words, as written on a cheque."""
    try:
        fils = cheques.to_fils(_dirhams(amount))
        answer = {"amount": cheques.format_aed(fils), "fils": fils,
                  "english": cheques.words_en(fils), "arabic": cheques.words_ar(fils)}
    except (ValueError, TypeError) as e:
        return _bad_input(str(e))
    refs = [{"title": s["title"], "url": s["urls"][0] if s["urls"] else None, "used_for": s["used_for"]}
            for s in CHEQUE_SOURCES["arabic"] if s["key"] in ("S1", "S2", "S7", "S10", "S13")]
    notes = ["The Arabic follows the grammar references of the table and has not yet been reviewed by a "
             "native speaker; the open cases are listed in ARABIC-REVIEW.md of the table."]
    return _frame("dubai-rent-cheques", answer, sources=refs, date_checked=CHEQUE_SOURCES["read_on"],
                  page=tables.PAGE_RENT, notes=notes)


# --------------------------------------------------------------------------
# Running a home
# --------------------------------------------------------------------------
def dubai_monthly_running_costs(kwh, water_m3, annual_rent=None, on=None, include_meter_charges=True):
    """One month of a Dubai home: electricity, water, sewerage fee and housing fee."""
    try:
        if kwh < 0 or water_m3 < 0 or (annual_rent is not None and annual_rent < 0):
            raise ValueError("quantities must not be negative")
        on = _checked_on(on) or tables.today()
        bill = running.dewa_bill(kwh, water_m3, on=on, include_meter_charges=include_meter_charges)
        res = running.monthly_costs(kwh, water_m3, annual_rent=annual_rent, on=on,
                                    include_meter_charges=include_meter_charges)
    except (ValueError, KeyError, TypeError) as e:
        return _bad_input(str(e).strip("'\""))
    ids = ["dewa.electricity_slabs", "dewa.electricity_fuel_surcharge", "dewa.water_slabs",
           "dewa.water_fuel_surcharge", "dewa.vat", "dm.sewerage_fee"]
    if include_meter_charges:
        ids += ["dewa.electricity_meter_service_charge", "dewa.water_meter_service_charge"]
    if annual_rent:
        ids.append("dm.housing_fee")
    answer = {"on": on, "kwh": kwh, "water_m3": water_m3, "annual_rent": annual_rent,
              "lines": res["lines"], "total": res["total"],
              "electricity": bill["electricity"], "water": bill["water"]}
    notes = ["District cooling is not included: its price is set per building by the provider.",
             "The fuel surcharge is set month by month; 'on' picks the month. Without the yearly rent the "
             "housing fee (rule dm.housing_fee) is left out."]
    if include_meter_charges:
        notes.append("Monthly meter service charges are included; DEWA's own tariff calculator leaves them out. "
                     "Pass include_meter_charges=false to match it.")
    recs = tables.by_ids("dubai-home-running-costs", ids, on)
    notes.append(_undated(recs, on))
    return _frame("dubai-home-running-costs", answer, recs, page=tables.PAGE_BUY_COSTS, notes=notes)


# The toll table holds the prices by time of day. They began on this day; before it there was one flat toll.
SALIK_BANDS_FROM = "2025-01-31"
_SALIK_START = {
    "title": "Salik announces implementation of variable toll pricing effective January 31, 2025",
    "publisher": "Salik Company PJSC",
    "url": "https://www.salik.ae/en/news/salik-announces-implementation-of-variable-toll-pricing-effective-january-31-2025",
    "where": "the first day of the prices by time of day"}


def dubai_salik_toll(when, ramadan=False, holiday_or_event=False):
    """The toll for one crossing of a Salik road gate at a local date and time."""
    try:
        res = running.salik_toll(when, ramadan=ramadan, holiday_or_event=holiday_or_event)
    except (ValueError, KeyError, TypeError, IndexError) as e:
        return _bad_input("'when' must be local time as YYYY-MM-DDTHH:MM (%s)" % str(e).strip("'\""))
    if when[:10] < SALIK_BANDS_FROM:
        out = _outside("The toll by time of day began on %s, and the tables hold no earlier toll." % SALIK_BANDS_FROM,
                       hint="The history of the toll since 2007 is in https://github.com/taza-ae/dubai-salik-parkin.")
        out["sources"] = [_SALIK_START]
        return out
    recs = tables.by_ids("dubai-home-running-costs", ("salik.toll", "salik.vat", "salik.paired_gates"), when[:10])
    notes = ["Ramadan timings and public-holiday days are not worked out from the date: pass ramadan or "
             "holiday_or_event when they apply."]
    return _frame("dubai-home-running-costs", res, recs, page=tables.PAGE_BUY_COSTS, notes=notes)


def dubai_parking_zone(code, on=None):
    """Read a Dubai public parking zone code such as 365C, or a zone letter such as AP: its tariff and its fares on a day."""
    try:
        on = _checked_on(on) or tables.today()
    except ValueError as e:
        return _bad_input(str(e))
    text = "".join(str(code).split()).upper()
    tariffs = running.data["tables"]["parking_tariffs"]
    known = sorted({t["zone_letters"] for t in tariffs})
    if text in known:
        rows = [t for t in tariffs if t["zone_letters"] == text]
        kinds = list(dict.fromkeys((t["description"], t["charging_hours"], t["days"]) for t in rows))
        res = {"letters": text, "premium": text.endswith("P") and len(text) == 2,
               "tariffs": [{"tariff": d, "charging_hours": h, "days": days,
                            "fares": [{"hours": float(t["duration_hours"]), "non_peak": _num(t["non_peak_aed"]),
                                       "peak": _num(t["peak_aed"])}
                                      for t in rows if (t["description"], t["charging_hours"], t["days"]) == (d, h, days)]}
                           for d, h, days in kinds]}
    else:
        try:
            res = running.parking_code(text)
        except (ValueError, TypeError):
            return _bad_input("%r is neither a zone code (three digits and one or two letters, like 365C) nor a zone "
                              "letter" % code, zone_letters=known)
        if not res["fares"]:
            return _outside("The tariff table has no fares for zone letters %r." % res["letters"],
                            hint="Zone letters in the table: %s." % ", ".join(known))
    recs = tables.by_ids("dubai-home-running-costs", ("parkin.zone_code", "parkin.zone_tariffs", "parkin.charging_hours",
                                                      "parkin.premium_peak_hour", "parkin.vat"), on)
    vat = next(r for r in recs if r["id"] == "parkin.vat")
    start, percent = vat["effective_from"], "%g%%" % (vat["value"] * 100)
    with_vat = on >= start
    if not with_vat:
        # the table holds the fares of today, VAT inside; its own calculator says what was paid on an earlier day
        try:
            for fare in [f for t in res.get("tariffs", [res]) for f in t["fares"]]:
                for key, peak in (("non_peak", False), ("peak", True)):
                    if fare[key] is not None:
                        fare[key] = running.parking_fee(res["letters"], fare["hours"], peak=peak, on=on)
        except ValueError:
            out = _outside("The tables do not hold the fares of zone %s on %s." % (res["letters"], on),
                           hint="On record before %s are only zones A to D and their premium forms, from 4 April 2025. "
                                "Since %s Parkin adds %s VAT to every parking fee; the fees before VAT did not change "
                                "that day. Ask without 'on' for the fares of today." % (start, start, percent))
            out["sources"] = vat["sources"]
            return out
    res = dict(res, on=on, vat_included=with_vat)
    if with_vat:
        notes = ["Fares are in AED as Parkin shows them, with %s VAT inside. VAT is charged on public parking since %s, on "
                 "top of an unchanged tariff: for an earlier day pass 'on'." % (percent, start)]
    else:
        notes = ["Fares are in AED as charged on %s, without VAT: Parkin adds %s VAT on top of the same tariff only since "
                 "%s. The records below describe the fares of today, with VAT." % (on, percent, start)]
    return _frame("dubai-home-running-costs", res, recs, page=tables.PAGE_BUY_COSTS, notes=notes)


def _num(text):
    return float(text) if text not in (None, "") else None


# --------------------------------------------------------------------------
# Words
# --------------------------------------------------------------------------
def glossary_lookup(term, limit=5):
    """A Dubai property term in English and Arabic, with the law that defines it."""
    term = (term or "").strip()
    if not term:
        return _bad_input("the term is empty")
    hits = _search.glossary(term, limit=max(1, min(int(limit), 10)))
    if not hits:
        return _outside("The glossary has no term matching %r." % term,
                        hint="It holds %d terms of Dubai property and tenancy law; try the English or the "
                             "Arabic word as a law or a DLD service writes it." % len(tables.GLOSSARY["terms"]))
    terms, sources = [], []
    for t in hits:
        item = {"id": t["id"], "english": t["term_en"], "arabic": t["term_ar"],
                "transliteration": t["transliteration"], "category": t["category"],
                "definition": t["definition_en"], "defined_in": t["defined_in"] or None}
        if t["also_known_as"]:
            item["also_known_as"] = t["also_known_as"].split(";")
        if t["related"]:
            item["related"] = t["related"].split(";")
        if t["taza_url"]:
            item["taza_page"] = t["taza_url"]
        terms.append(item)
        src = {"title": t["source_ar"], "url": t["source_ar_url"], "where": t["defined_in"] or None}
        if t["source_ar"] and src not in sources:
            sources.append(src)
    notes = ["Each Arabic term is written as it appears in the Dubai law or the Dubai Land Department "
             "service or file named as its source."]
    page = next((t["taza_page"] for t in terms if t.get("taza_page")), tables.PAGE_SOURCES)
    return _frame("dubai-property-glossary", {"query": term, "terms": terms}, sources=sources, page=page, notes=notes)


# --------------------------------------------------------------------------
# Addresses
# --------------------------------------------------------------------------
_MAKANI_SOURCES = [
    {"title": "Makani, Dubai's official address system", "publisher": "Dubai Municipality",
     "url": "https://www.makani.ae/", "where": "the number of each entrance, on the official map"},
    {"title": "Open data for Makani (web-service manual)", "publisher": "Dubai Municipality",
     "url": "https://www.dm.gov.ae/open-data/open-data-for-makani/",
     "where": "sample numbers and coordinates the conversion was checked against"},
]
_MAKANI_NOTE = ("A Makani number is a grid reference: five digits of metres east and five of metres north in "
                "MGRS zone 40R. The conversion is arithmetic, done offline. It does not check that a plate with "
                "this number exists, and it names no building: for that, open the official map.")


def makani_to_coordinates(makani_number):
    """A Makani number as latitude and longitude."""
    try:
        d = _makani.decode(makani_number)
    except _makani.MakaniError as e:
        return _bad_input(str(e), example="30032 95320")
    answer = {"makani": _makani.format_makani(makani_number), "latitude": d["lat"], "longitude": d["lon"],
              "mgrs": d["mgrs"], "region": d["region"], "ambiguous": d["ambiguous"],
              "official_map": _makani.makani_url(makani_number)}
    notes = [_MAKANI_NOTE]
    if d["ambiguous"]:
        answer["candidates"] = [{"latitude": c["lat"], "longitude": c["lon"], "mgrs": c["mgrs"],
                                 "region": c["region"]} for c in d["candidates"]]
        notes.append("This number has two readings inside Dubai (the mainland and Hatta). Both are in "
                     "'candidates'; the official map settles which one a plate belongs to.")
    return _frame("makani", answer, sources=_MAKANI_SOURCES, page=_makani.taza_url(d["lat"], d["lon"]), notes=notes)


def coordinates_to_makani(latitude, longitude):
    """The Makani number of a point in Dubai."""
    try:
        latitude, longitude = float(latitude), float(longitude)
        if not _makani.in_dubai(latitude, longitude):
            return _outside("The point %.5f, %.5f is outside Dubai. Makani numbers exist only in the Emirate "
                            "of Dubai; other emirates use their own systems." % (latitude, longitude))
        number = _makani.encode(latitude, longitude)
    except (_makani.MakaniError, ValueError, TypeError) as e:
        return _bad_input(str(e))
    answer = {"latitude": latitude, "longitude": longitude, "makani": number,
              "mgrs": _makani.to_mgrs(latitude, longitude), "official_map": _makani.makani_url(number)}
    notes = [_MAKANI_NOTE, "The number is the grid point nearest to the coordinates, to one metre. The plate "
                           "on a building marks its entrance, which may be some metres from a point you picked."]
    return _frame("makani", answer, sources=_MAKANI_SOURCES, page=_makani.taza_url(latitude, longitude), notes=notes)


_ADDRESS_SOURCES = [
    {"title": "P.O. Box rental", "publisher": "Emirates Post",
     "url": "https://www.emiratespost.ae/all-services/rent-personal-po-box",
     "where": "mail in the UAE is delivered to P.O. Boxes"},
    {"title": "Address metadata for the United Arab Emirates (AE)", "publisher": "Google address data service",
     "url": "https://chromium-i18n.appspot.com/ssl-address/data/AE",
     "where": "no postcode field; street address and emirate required", "kind": "reference, not an authority"},
]


def uae_address(emirate, building=None, street=None, area=None, unit=None, makani_number=None, po_box=None,
                name=None, language="en"):
    """A UAE postal address laid out line by line, with the emirate's official name and code."""
    e = _address.emirate(str(emirate or ""))
    if not e:
        return _bad_input("unknown emirate %r" % emirate,
                          emirates=[x["name_en"] for x in tables.EMIRATES["emirates"]])
    if language not in ("en", "ar"):
        return _bad_input("language must be 'en' or 'ar'")
    fields = {"name": name, "unit": unit, "building": building, "street": street, "area": area,
              "makani": makani_number, "po_box": po_box, "emirate": emirate}
    try:
        lines = _address.format_address(fields, lang=language)
    except ValueError as err:
        return _bad_input(str(err))
    answer = {"lines": lines,
              "emirate": {"code": e["code"], "english": e["en"], "arabic": e["ar"]},
              "postcode": {"value": _address.postal_code_value(False), "if_a_form_requires_one":
                           _address.postal_code_value(True),
                           "why": "The UAE has no postal codes. Leave the field empty; 00000 is a common "
                                  "stand-in when a form refuses an empty value, not an official code."}}
    notes = ["Only the layout is produced here. Nothing checks that the street, building or P.O. Box exists."]
    return _frame("makani", answer, sources=_ADDRESS_SOURCES, notes=notes)


def to_text(result):
    """The result as indented JSON, for clients that show only text."""
    return json.dumps(result, ensure_ascii=False, indent=1)
