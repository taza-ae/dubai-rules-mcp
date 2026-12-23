"""Dubai move-in costs: what a tenant pays before getting the keys to a rented home in Dubai,
what comes back, and when. Every figure comes from records/items.json, each with its source.

Source: Taza (https://taza.ae), dubai-move-in-costs. Information, not legal or financial advice.
"""
import json
import math
import os

__version__ = "1.0.1"

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "data.json"), encoding="utf-8") as _f:
    DATA = json.load(_f)

ITEMS = DATA["items"]
TIMELINE = DATA["timeline"]
SOURCES = DATA["sources"]

EXTRAS = {
    # key: (record id, comes back?, English label, Arabic label)
    "cooling_deposit": ("cooling.account", True, "District cooling deposit", "تأمين التبريد المركزي"),
    "cooling_connection": ("cooling.account", False, "District cooling connection", "رسوم توصيل التبريد المركزي"),
    "gas_deposit": ("gas.account", True, "Gas deposit", "تأمين الغاز"),
    "gas_connection": ("gas.account", False, "Gas connection", "رسوم توصيل الغاز"),
    "internet_setup": ("internet.setup", False, "Internet installation", "تركيب الإنترنت"),
    "permit_deposit": ("building.move_in_permit", True, "Move-in permit deposit", "تأمين تصريح الانتقال"),
    "permit_fee": ("building.move_in_permit", False, "Move-in permit fee", "رسوم تصريح الانتقال"),
}


def r2(x):
    """Round to fils, half up (the same in the JavaScript library)."""
    return math.floor(x * 100 + 0.5 + 1e-9) / 100


def record(rid, on=None):
    """The record with this id in force on the date `on` (ISO string); the latest one if `on` is None."""
    cands = [it for it in ITEMS if it["id"] == rid]
    if not cands:
        raise KeyError(rid)
    if on is None:
        live = [it for it in cands if it.get("effective_to") is None]
        return live[0] if live else cands[-1]
    for it in cands:
        start = it.get("effective_from") or "0000"
        end = it.get("effective_to") or "9999"
        if start[:10] <= on <= end:
            return it
    return cands[0]


def rdc_claim_fee(amount, channel="online"):
    """Rental Disputes Center fee to claim `amount` AED (for example an unreturned deposit).
    channel: 'online' or 'trustee_centre'. Returns the total in AED."""
    v = record("rdc.money_claim_fee")["value"]
    court = min(v["max"], max(v["min"], amount * v["rate"]))
    total = court + v["process_service"] + v["knowledge"] + v["innovation"]
    if channel == "trustee_centre":
        total += v["trustee_centre_partner_fee"] * (1 + v["vat_on_partner_fee"])
    return r2(total)


def move_in_costs(annual_rent, home="flat", furnished=False, cheques=4, broker=True,
                  commission_rate=0.05, deposit_rate=None, ejari="online", meter="small",
                  extras=None, renewal_increase_pct=0.0, renewal_commission_rate=0.0, on=None):
    """Everything paid before the keys, split into rent paid ahead, money that comes back and money that is gone;
    plus year one, year two and move-out.

    annual_rent  yearly rent in AED
    home         'flat' or 'villa' (sets the DEWA deposit)
    furnished    True or False (sets the customary deposit: 10% or 5%)
    cheques      number of rent cheques (the first is paid before the keys)
    broker       False when renting directly from the owner (no commission)
    deposit_rate your contract's deposit as a share of the rent, to replace the custom
    ejari        'online' or 'trustee_centre'
    meter        'small' or 'large' DEWA meter
    extras       dict of amounts the providers quote, keys in EXTRAS
    renewal_increase_pct   year-two rent change in percent (see the legal cap in dubai-property-rules)
    renewal_commission_rate  commission on renewal, if your broker charges one (0 by default)
    on           ISO date to use the figures in force that day
    """
    if annual_rent <= 0:
        raise ValueError("annual_rent must be positive")
    if cheques < 1 or int(cheques) != cheques:
        raise ValueError("cheques must be a whole number, 1 or more")
    if home not in ("flat", "villa"):
        raise ValueError("home must be 'flat' or 'villa'")
    if ejari not in ("online", "trustee_centre"):
        raise ValueError("ejari must be 'online' or 'trustee_centre'")
    if meter not in ("small", "large"):
        raise ValueError("meter must be 'small' or 'large'")
    extras = extras or {}
    for k in extras:
        if k not in EXTRAS:
            raise ValueError("unknown extra: " + k)

    vat = 0.05
    items = []

    def add(rid, amount, bucket, label=None, label_ar=None):
        rec = record(rid, on)
        items.append({
            "id": rid, "label": label or rec["title"], "label_ar": label_ar or rec["title_ar"],
            "amount": r2(amount), "bucket": bucket, "stage": rec["stage"], "step": rec["step"], "basis": rec["basis"],
        })

    add("rent.first_cheque", annual_rent / cheques, "rent")
    dep = record("deposit.security", on)["value"]
    rate = deposit_rate if deposit_rate is not None else dep["furnished" if furnished else "unfurnished"]
    add("deposit.security", annual_rent * rate, "returned")
    commission = r2(annual_rent * commission_rate) if broker else 0.0
    if broker and commission_rate > 0:
        add("agency.commission", commission * (1 + vat), "spent",
            "Broker's commission + 5% VAT", "عمولة الوسيط مع ضريبة القيمة المضافة 5%")
    ejari_fee = record("ejari.registration", on)["value"][ejari]
    add("ejari.registration", ejari_fee, "spent")
    add("dewa.security_deposit", record("dewa.security_deposit", on)["value"][home], "returned")
    add("dewa.activation", record("dewa.activation", on)["value"][meter + "_meter"], "spent")
    for k, amount in extras.items():
        if amount:
            rid, back, en, ar = EXTRAS[k]
            add(rid, amount, "returned" if back else "spent", en, ar)

    def total(bucket):
        return r2(sum(i["amount"] for i in items if i["bucket"] == bucket))

    rent_part, back_part, gone_part = total("rent"), total("returned"), total("spent")
    housing_rate = record("dm.housing_fee", on)["value"]
    housing1 = r2(annual_rent * housing_rate)
    year1_extra = r2(gone_part + housing1)

    rent2 = r2(annual_rent * (1 + renewal_increase_pct / 100))
    ejari2 = record("ejari.renewal", on)["value"][ejari]
    commission2 = r2(r2(rent2 * renewal_commission_rate) * (1 + vat)) if renewal_commission_rate else 0.0
    housing2 = r2(rent2 * housing_rate)
    year2_extra = r2(ejari2 + commission2 + housing2)

    move_out_fee = record("dewa.move_out_fee", on)["value"][meter + "_meter"]
    security = next(i["amount"] for i in items if i["id"] == "deposit.security")

    return {
        "inputs": {"annual_rent": annual_rent, "home": home, "furnished": furnished, "cheques": cheques,
                   "broker": broker, "commission_rate": commission_rate if broker else 0.0, "deposit_rate": rate,
                   "ejari": ejari, "meter": meter, "extras": dict(extras),
                   "renewal_increase_pct": renewal_increase_pct, "renewal_commission_rate": renewal_commission_rate,
                   "on": on},
        "items": items,
        "before_keys": {"total": r2(rent_part + back_part + gone_part), "rent": rent_part,
                        "returned": back_part, "spent": gone_part},
        "housing_fee_monthly": r2(housing1 / 12),
        "year_one": {"rent": r2(annual_rent), "fees_before_keys": gone_part, "housing_fee": housing1,
                     "total": r2(annual_rent + year1_extra), "extra_over_rent": year1_extra,
                     "extra_pct_of_rent": r2(year1_extra / annual_rent * 100)},
        "year_two": {"rent": rent2, "ejari": ejari2, "commission": commission2, "housing_fee": housing2,
                     "total": r2(rent2 + year2_extra), "extra_over_rent": year2_extra,
                     "extra_pct_of_rent": r2(year2_extra / rent2 * 100)},
        "move_out": {"dewa_move_out_fee": move_out_fee, "deposits_held": back_part,
                     "back_if_nothing_deducted": r2(back_part - move_out_fee),
                     "rdc_fee_to_claim_security_deposit": rdc_claim_fee(security)},
    }


def _fmt(x):
    return "{:,.2f}".format(x)


def checklist(result, lang="en"):
    """A printable checklist (list of lines) in English ('en') or Arabic ('ar') for a move_in_costs() result."""
    ar = lang == "ar"
    cur = "درهم" if ar else "AED"
    by_step = {}
    for it in result["items"]:
        by_step.setdefault(it["step"], []).append(it)
    lines = []
    for st in TIMELINE["steps"]:
        lines.append("[ ] " + (st["day_ar"] if ar else st["day"]) + ": " + (st["ar"] if ar else st["en"]))
        for it in by_step.get(st["id"], []):
            back = {"returned": "يُسترد" if ar else "comes back", "spent": "لا يُسترد" if ar else "gone",
                    "rent": "إيجار مدفوع مقدماً" if ar else "rent paid ahead"}[it["bucket"]]
            lines.append("    - " + (it["label_ar"] if ar else it["label"]) + ": " + _fmt(it["amount"]) + " " + cur
                         + " (" + back + ")")
        if st["id"] == "first_bill":
            lines.append("    - " + ("رسوم السكن شهرياً" if ar else "Housing fee each month") + ": "
                         + _fmt(result["housing_fee_monthly"]) + " " + cur)
    b = result["before_keys"]
    if ar:
        lines.append("المجموع قبل استلام المفاتيح: {} درهم، منها إيجار {}، ويُسترد لاحقاً {}، ولا يُسترد {}.".format(
            _fmt(b["total"]), _fmt(b["rent"]), _fmt(b["returned"]), _fmt(b["spent"])))
    else:
        lines.append("Total before the keys: AED {}, of which rent {}, comes back later {}, gone {}.".format(
            _fmt(b["total"]), _fmt(b["rent"]), _fmt(b["returned"]), _fmt(b["spent"])))
    lines.append("Source: Taza (https://taza.ae), dubai-move-in-costs. " + (
        "معلومات وليست استشارة قانونية." if ar else "Information, not legal advice."))
    return lines
