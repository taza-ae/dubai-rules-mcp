"""What a home in Dubai costs to run: DEWA electricity and water, the sewerage fee, the housing fee,
Salik tolls and public parking, from cited official records.

    import dubai_home_running_costs as hrc
    hrc.dewa_bill(1200, 18)["total"]          # 531.72, as DEWA's own calculator
    hrc.housing_fee(55_000)["monthly"]        # 229.17
    hrc.salik_toll("2026-12-14T08:30")        # {'band': 'peak', 'toll': 6, 'vat': 0.3, 'total': 6.3, ...}
    hrc.parking_code("365N")["name_en"]       # 'AL QOUZ IND.SECOND'

Every function takes on="YYYY-MM-DD" to use the records of another date. Amounts are in AED,
rounded half up to fils. Source: Taza (https://taza.ae), dubai-home-running-costs, CC BY 4.0.
"""
import datetime as _dt
import json as _json
import os as _os
import re as _re
from decimal import ROUND_HALF_UP as _HALF_UP, Decimal as _D

__all__ = ["data", "rule", "source", "dewa_bill", "sewerage_fee", "housing_fee", "salik_toll",
           "parking_code", "parking_fee", "monthly_costs", "fuel_surcharge_history", "GALLONS_PER_M3"]
__version__ = "1.1.0"

with open(_os.path.join(_os.path.dirname(__file__), "data.json"), encoding="utf-8") as _f:
    data = _json.load(_f)

GALLONS_PER_M3 = 219.969  # imperial gallons in a cubic metre (1 gallon = 4.54609 litres)
_CODE = _re.compile(r"^\s*(\d{3})\s*([A-Za-z]{1,2})\s*$")


def _today():
    return _dt.date.today().isoformat()


def _r2(x):
    """Round half up to fils, after clearing binary noise beyond the sixth decimal."""
    return float(_D(repr(round(x, 6))).quantize(_D("0.01"), rounding=_HALF_UP))


def rule(rule_id, on=None):
    """The version of a record in force on a date (default today)."""
    on = on or _today()
    for r in data["rules"]:
        if r["id"] != rule_id:
            continue
        start, end = r["effective_from"], r["effective_to"]
        if (start is None or start <= on) and (end is None or on < end):
            return r
    raise KeyError("no record %s in force on %s" % (rule_id, on))


def _first_day(rule_id):
    """The first version of a record, whatever the date."""
    return next(r for r in data["rules"] if r["id"] == rule_id)


def source(source_id):
    """The official source behind a record: title, url, archived copy, date read."""
    return data["sources"][source_id]


def _bands(qty, slabs):
    """Charge qty band by band; slabs are [{'up_to': n or None, rate}]."""
    lines, lower = [], 0.0
    for s in slabs:
        rate = s.get("aed_per_kwh", s.get("aed_per_unit"))
        upper = s.get("up_to_kwh", s.get("up_to"))
        top = qty if upper is None else min(qty, upper)
        used = max(0.0, top - lower)
        lines.append({"from": lower, "to": upper, "quantity": round(used, 6), "rate": rate, "amount": _r2(used * rate)})
        if upper is None or qty <= upper:
            lower = qty
            break
        lower = upper
    return lines


def _section(lines, vat_rate):
    sub = _r2(sum(l["amount"] for l in lines))
    vat = _r2(sub * vat_rate)
    return {"lines": lines, "subtotal": sub, "vat": vat, "total": _r2(sub + vat)}


def dewa_bill(kwh, water_m3, on=None, include_meter_charges=False, electricity_meter_type=1, water_meter_type=1):
    """A residential DEWA electricity and water bill for one month, as DEWA's tariff calculator works it out.

    kwh: electricity used in the month; water_m3: water used in cubic metres.
    The calculator leaves out meter service charges; pass include_meter_charges=True to add them.
    The sewerage and housing fees, also on the bill, are separate functions.
    For dates before the March 2025 billing cycle, water is converted to imperial gallons and priced per gallon.
    """
    on = on or _today()
    vat = rule("dewa.vat", on)["value"]
    e_lines = [dict(l, item="electricity slab") for l in _bands(float(kwh), rule("dewa.electricity_slabs", on)["value"])]
    fs = rule("dewa.electricity_fuel_surcharge", on)["value"]
    e_lines.append({"item": "electricity fuel surcharge", "quantity": float(kwh), "rate": fs, "amount": _r2(kwh * fs)})
    slabs = rule("dewa.water_slabs", on)
    qty = float(water_m3) if slabs["measure"] == "m3" else float(water_m3) * GALLONS_PER_M3
    w_lines = [dict(l, item="water slab") for l in _bands(qty, slabs["value"])]
    wfs = rule("dewa.water_fuel_surcharge", on)["value"]
    w_lines.append({"item": "water fuel surcharge", "quantity": round(qty, 6), "rate": wfs, "amount": _r2(qty * wfs)})
    if include_meter_charges:
        em = rule("dewa.electricity_meter_service_charge", on)["value"]["type_%d" % electricity_meter_type]
        wm = rule("dewa.water_meter_service_charge", on)["value"]["type_%d" % water_meter_type]
        e_lines.append({"item": "electricity meter service charge", "quantity": 1, "rate": em, "amount": em})
        w_lines.append({"item": "water meter service charge", "quantity": 1, "rate": wm, "amount": wm})
    e, w = _section(e_lines, vat), _section(w_lines, vat)
    return {"on": on, "electricity": e, "water": w, "water_measure": slabs["measure"], "total": _r2(e["total"] + w["total"])}


def sewerage_fee(water_m3, on=None, network="public_network", occupant_is_uae_national=False):
    """Dubai Municipality sewerage fee for a month's water, collected on the DEWA bill.

    network: 'public_network', 'private_network_dm' or 'private_network_other'.
    Water in m³ is converted to imperial gallons (219.969 a cubic metre).
    """
    on = on or _today()
    gallons = float(water_m3) * GALLONS_PER_M3
    if occupant_is_uae_national:
        return {"on": on, "gallons": round(gallons, 3), "rate": 0, "amount": 0.0, "note": "units occupied by UAE nationals are outside the decree"}
    rate = rule("dm.sewerage_fee", on)["value"][network]
    return {"on": on, "gallons": round(gallons, 3), "rate": rate, "amount": _r2(gallons * rate)}


def housing_fee(annual_rent, on=None):
    """Dubai Municipality housing fee: 5% of the yearly rent, billed monthly on the DEWA bill."""
    rate = rule("dm.housing_fee", on)["value"]
    yearly = _r2(annual_rent * rate)
    return {"rate": rate, "annual": yearly, "monthly": _r2(annual_rent * rate / 12)}


def _band_at(schedule, hhmm):
    m = int(hhmm[:2]) * 60 + int(hhmm[3:5])
    for b in schedule:
        f = int(b["from"][:2]) * 60 + int(b["from"][3:])
        t = int(b["to"][:2]) * 60 + int(b["to"][3:])
        inside = f <= m < t if f < t else (m >= f or m < t)
        if inside:
            return b
    raise ValueError("no Salik band for %s" % hhmm)


def salik_toll(when, ramadan=False, holiday_or_event=False):
    """Toll for one crossing of a Salik gate at a local time 'YYYY-MM-DDTHH:MM'.

    ramadan: use the Ramadan timings. holiday_or_event: a public holiday or event day, when Sunday
    rates do not apply (the Monday-to-Saturday rates are used).
    """
    day = _dt.date.fromisoformat(when[:10])
    hhmm = when[11:16]
    sunday = day.weekday() == 6 and not holiday_or_event
    key = ("ramadan_" if ramadan else "") + ("sunday" if sunday else "mon_sat")
    band = _band_at(rule("salik.toll", day.isoformat())["value"][key], hhmm)
    try:
        vat_rate = rule("salik.vat", day.isoformat())["value"]
    except KeyError:
        vat_rate = 0
    vat = _r2(band["aed"] * vat_rate)
    return {"when": when, "schedule": key, "band": band["band"], "toll": band["aed"], "vat": vat, "total": _r2(band["aed"] + vat)}


def parking_code(code):
    """Read a public parking zone code such as '365N': community number and name, tariff letters, fares."""
    m = _CODE.match(code)
    if not m:
        raise ValueError("not a parking zone code: %r (expected 3 digits and 1 or 2 letters, like 365C)" % code)
    num, letters = int(m.group(1)), m.group(2).upper()
    comm = next((c for c in data["tables"]["dm_communities"] if int(c["community_no"]) == num), None)
    fares = [t for t in data["tables"]["parking_tariffs"] if t["zone_letters"] == letters]
    return {
        "code": "%d%s" % (num, letters),
        "community_no": num,
        "name_en": comm["name_en"] if comm else None,
        "name_ar": comm["name_ar"] if comm else None,
        "rta_paid_parking_area": (comm or {}).get("rta_paid_parking_area") or None,
        "letters": letters,
        "premium": letters.endswith("P") and len(letters) == 2,
        "tariff": fares[0]["description"] if fares else None,
        "charging_hours": fares[0]["charging_hours"] if fares else None,
        "days": fares[0]["days"] if fares else None,
        "fares": [{"hours": float(t["duration_hours"]), "non_peak": float(t["non_peak_aed"]), "peak": float(t["peak_aed"])} for t in fares],
    }


_STANDARD = ("A", "AP", "B", "BP", "C", "CP", "D", "DP")


def parking_fee(zone, hours, peak=False, on=None):
    """Fare for a ticket of the given length in a zone ('AP', 'B', or a full code like '365C').

    Only durations Parkin lists for the zone are answered; others raise ValueError. The fare is what a driver pays on
    the date `on` (default today): with 5% VAT from 1 June 2026, without it before. Dates before that day are answered
    for the standard zones A to D and their premium forms, back to 4 April 2025, the start of the present tariff.
    """
    on = on or _today()
    vat = _first_day("parkin.vat")
    letters = parking_code(zone)["letters"] if _CODE.match(zone) else zone.upper()
    for t in data["tables"]["parking_tariffs"]:
        if t["zone_letters"] == letters and float(t["duration_hours"]) == float(hours):
            fare = float(t["peak_aed"] if peak else t["non_peak_aed"])
            if on >= vat["effective_from"]:
                return fare
            if letters not in _STANDARD or on < _first_day("parkin.premium_peak_hour")["effective_from"]:
                raise ValueError("the fare of zone %s on %s is not on record" % (letters, on))
            return _r2(fare / (1 + vat["value"]))
    raise ValueError("Parkin lists no %g-hour fare for zone %s" % (hours, letters))


def monthly_costs(kwh, water_m3, annual_rent=None, on=None, salik=(), include_meter_charges=True,
                  network="public_network", occupant_is_uae_national=False):
    """One month of a home's running costs: DEWA electricity and water, sewerage fee, housing fee, Salik.

    salik: local times of gate crossings in the month ('YYYY-MM-DDTHH:MM'), or (when, count) pairs.
    District cooling is not included: its price is set per building.
    """
    on = on or _today()
    bill = dewa_bill(kwh, water_m3, on=on, include_meter_charges=include_meter_charges)
    lines = [
        {"item": "electricity (DEWA, with VAT)", "amount": bill["electricity"]["total"]},
        {"item": "water (DEWA, with VAT)", "amount": bill["water"]["total"]},
        {"item": "sewerage fee", "amount": sewerage_fee(water_m3, on, network, occupant_is_uae_national)["amount"]},
    ]
    if annual_rent:
        lines.append({"item": "housing fee", "amount": housing_fee(annual_rent, on)["monthly"]})
    if salik:
        total = 0.0
        for s in salik:
            when, count = (s, 1) if isinstance(s, str) else s
            total += salik_toll(when)["total"] * count
        lines.append({"item": "Salik", "amount": _r2(total)})
    return {"on": on, "lines": lines, "total": _r2(sum(l["amount"] for l in lines))}


def fuel_surcharge_history():
    """DEWA's fuel surcharge for each month on record, as read from archived copies of its tariff page."""
    return data["tables"]["dewa_fuel_surcharge"]
