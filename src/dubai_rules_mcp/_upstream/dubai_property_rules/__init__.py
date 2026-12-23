"""Dubai purchase, mortgage and rent rules as data, with their official sources.

By Taza (https://taza.ae). Data CC BY 4.0, code MIT. Not legal or financial advice.
Every function reads the bundled rules.json, built from the repository's rules/ folder.
"""
import datetime as _dt
import json as _json
import math as _math
import os as _os

__version__ = "1.0.1"
__all__ = ["data", "rule", "source", "purchase_costs", "max_loan", "max_rent_increase",
           "ejari_fee", "golden_visa_eligible", "early_settlement_fee"]

with open(_os.path.join(_os.path.dirname(__file__), "rules.json"), encoding="utf-8") as _f:
    data = _json.load(_f)


def _money(x):
    """Round half up to fils (2 decimals), the same way as the JavaScript library."""
    return _math.floor(x * 100 + 0.5 + 1e-9) / 100


def _today():
    return _dt.date.today().isoformat()


def rule(rule_id, on=None):
    """The record of a rule in force on a date ('YYYY-MM-DD', default today).

    A rule with no stated start date counts as in force from the start.
    Raises KeyError if no version of the rule is in force on that date.
    """
    on = on or _today()
    for r in data["rules"]:
        if r["id"] != rule_id:
            continue
        if r["effective_from"] and on < r["effective_from"]:
            continue
        if r["effective_to"] and on > r["effective_to"]:
            continue
        return r
    raise KeyError("no version of %s in force on %s" % (rule_id, on))


def source(source_id):
    """The source record (title, publisher, url, archive) behind a rule."""
    return data["sources"][source_id]


def _v(rule_id, on):
    return rule(rule_id, on)["value"]


def _line(lines, rule_id, label, amount):
    lines.append({"rule": rule_id, "label": label, "amount": _money(amount)})


def purchase_costs(price, loan=0, off_plan=False, property_kind="apartment_or_villa",
                   mortgage_same_day=True, on=None):
    """Government and trustee fees for registering a purchase, in AED.

    price: sale value. loan: mortgage amount (0 for cash).
    off_plan: True for a first sale by the developer registered in Oqood.
    property_kind: 'apartment_or_villa', 'land_unified_map' or 'land_outside_dm' (map fee).
    mortgage_same_day: completed homes only; the mortgage trustee fee is not charged
    when the mortgage is registered on the same day as the sale.
    The transfer (or Oqood) fee is shown in full: by law it is shared equally by seller
    and buyer unless agreed otherwise. Agency, bank and developer fees are not included.
    """
    if price <= 0 or loan < 0:
        raise ValueError("price must be positive and loan not negative")
    vat = _v("uae.vat_rate", on)
    lines = []
    if off_plan:
        _line(lines, "dld.oqood_fee", "Oqood registration fee, 4% of the price", price * _v("dld.oqood_fee", on))
    else:
        _line(lines, "dld.transfer_fee", "DLD transfer fee, 4% of the price", price * _v("dld.transfer_fee", on))
        _line(lines, "dld.title_deed_fee", "Title deed", _v("dld.title_deed_fee", on))
        _line(lines, "dld.map_fee", "Map fee", _v("dld.map_fee", on)[property_kind])
        fee = None
        for band in _v("dld.trustee_fee_sale", on):
            if ("sale_value_lt" in band and price < band["sale_value_lt"]) or \
               ("sale_value_gte" in band and price >= band["sale_value_gte"]):
                fee = band["fee"]
        _line(lines, "dld.trustee_fee_sale", "Trustee office fee + VAT", fee * (1 + vat))
    _line(lines, "dld.knowledge_fee", "Knowledge fee", _v("dld.knowledge_fee", on))
    _line(lines, "dld.innovation_fee", "Innovation fee", _v("dld.innovation_fee", on))
    if loan > 0:
        _line(lines, "dld.mortgage_registration_fee", "Mortgage registration, 0.25% of the loan",
              loan * _v("dld.mortgage_registration_fee", on))
        if not off_plan:
            _line(lines, "dld.title_deed_fee", "Title deed for the mortgage", _v("dld.title_deed_fee", on))
        _line(lines, "dld.knowledge_fee", "Knowledge fee (mortgage)", _v("dld.knowledge_fee", on))
        _line(lines, "dld.innovation_fee", "Innovation fee (mortgage)", _v("dld.innovation_fee", on))
        trustee = _v("dld.trustee_fee_mortgage", on)
        if off_plan:
            _line(lines, "dld.trustee_fee_mortgage", "Trustee fee for the mortgage + VAT", trustee["off_plan"] * (1 + vat))
        elif not mortgage_same_day:
            _line(lines, "dld.trustee_fee_mortgage", "Trustee fee for the mortgage + VAT", trustee["completed"] * (1 + vat))
    return {"lines": lines, "total": _money(sum(l["amount"] for l in lines))}


def max_loan(price, buyer="expatriate", first_home=True, off_plan=False, on=None):
    """Largest loan the CBUAE LTV caps allow, in AED.

    buyer: 'expatriate' or 'uae_national'. first_home: first house / owner occupier.
    Returns ltv, max_loan, min_down_payment and a note where the text leaves a gap.
    """
    if price <= 0:
        raise ValueError("price must be positive")
    if buyer not in ("expatriate", "uae_national"):
        raise ValueError("buyer must be 'expatriate' or 'uae_national'")
    home = "off_plan" if off_plan else ("first" if first_home else "second_or_investment")
    rows = _v("cbuae.ltv", on)
    note = None
    ltv = None
    for r in rows:
        if r["home"] != home or r["buyer"] not in (buyer, "any"):
            continue
        if "property_value_lt" in r and not price < r["property_value_lt"]:
            continue
        if "property_value_lte" in r and not price <= r["property_value_lte"]:
            continue
        if "property_value_gt" in r and not price > r["property_value_gt"]:
            continue
        ltv = r["ltv_max"]
        break
    if ltv is None:
        # exactly AED 5,000,000 for an expatriate's first home: the text covers
        # 'less than' and 'more than' only; apply the lower cap.
        ltv = min(r["ltv_max"] for r in rows if r["home"] == home and r["buyer"] == buyer)
        note = "price not covered by the wording of the regulation; the lower cap is applied"
    loan = _money(price * ltv)
    return {"ltv": ltv, "max_loan": loan, "min_down_payment": _money(price - loan), "note": note}


def max_rent_increase(current_rent, index_average, on=None):
    """Highest rent allowed at renewal under Decree 43/2013.

    current_rent: yearly rent now. index_average: the average rent of similar units
    from the official DLD Rental Index. Returns gap_pct, max_increase_pct, max_new_rent.
    """
    if current_rent <= 0 or index_average <= 0:
        raise ValueError("rents must be positive")
    gap = (index_average - current_rent) / index_average * 100
    increase = 0
    for band in _v("rent.increase_cap", on):
        if "gap_gt" in band:
            if gap > band["gap_gt"]:
                increase = band["max_increase"]
        elif "gap_min" in band:
            low = band["gap_min"] - 1  # 11..20 is read as above 10 and up to 20
            if low < gap <= band["gap_max"]:
                increase = band["max_increase"]
    return {"gap_pct": _money(gap), "max_increase_pct": increase,
            "max_new_rent": _money(current_rent * (1 + increase / 100))}


def ejari_fee(channel="online", on=None):
    """Ejari registration fee in AED: channel 'online' or 'trustee_centre'."""
    return _v("ejari.registration_fee", on)[channel]["total"]


def golden_visa_eligible(total_value, own_share_value=None, on=None):
    """Whether owned property reaches the Golden Visa threshold.

    total_value: value of all qualifying properties in Dubai.
    own_share_value: for joint ownership, the value of the applicant's share.
    Other conditions (bank letter for a mortgage, lien, being in the UAE) are in the rule record.
    """
    threshold = _v("golden_visa.property_threshold", on)
    value = total_value if own_share_value is None else own_share_value
    return {"eligible": value >= threshold, "threshold": threshold, "value_counted": value}


def early_settlement_fee(outstanding, on=None):
    """Highest fee a bank may charge to settle a home loan early, in AED."""
    cap = _v("cbuae.early_settlement_fee_cap", on)
    return _money(min(outstanding * cap["rate"], cap["max_aed"]))
