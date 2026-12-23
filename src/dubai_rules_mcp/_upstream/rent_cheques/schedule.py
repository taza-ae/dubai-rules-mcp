"""Rent cheque schedule: dates, amounts that add up exactly, CSV and calendar.

The JavaScript twin is js/src/schedule.js; both must give identical output
for every case in tests/schedules.json.
"""

import datetime as _dt

from .words import AmountError, format_aed, to_fils, words_ar, words_en

WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKDAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]

# Saturday and Sunday: the UAE federal weekend since 1 January 2022.
UAE_WEEKEND = (6, 7)


class ScheduleError(ValueError):
    """Raised for settings a schedule cannot be made from."""


def _parse_date(value, name):
    if isinstance(value, _dt.datetime):
        raise ScheduleError("%s must be a date, not a datetime" % name)
    if isinstance(value, _dt.date):
        if not 1900 <= value.year <= 2198:
            raise ScheduleError("%s must be between 1900 and 2198" % name)
        return value
    if isinstance(value, str):
        try:
            y, m, d = value.strip().split("-")
            if len(y) != 4 or len(m) != 2 or len(d) != 2:
                raise ValueError
            day = _dt.date(int(y), int(m), int(d))
        except ValueError:
            raise ScheduleError("%s must be YYYY-MM-DD, got %r" % (name, value))
        if not 1900 <= day.year <= 2198:
            raise ScheduleError("%s must be between 1900 and 2198" % name)
        return day
    raise ScheduleError("%s must be a date or a YYYY-MM-DD string" % name)


def _last_day(year, month):
    if month == 12:
        return 31
    return (_dt.date(year, month + 1, 1) - _dt.timedelta(days=1)).day


def add_months(start, months, month_end="clamp"):
    """Add whole months to a date.

    month_end='clamp': 31 January + 1 month = 28 or 29 February, and
    31 January + 2 months = 31 March (always counted from the start date).
    month_end='keep': a start on the last day of a month gives the last day of
    every month (28 February + 1 month = 31 March).
    """
    if month_end not in ("clamp", "keep"):
        raise ScheduleError("month_end must be 'clamp' or 'keep'")
    index = start.year * 12 + (start.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    last = _last_day(year, month)
    if month_end == "keep" and start.day == _last_day(start.year, start.month):
        return _dt.date(year, month, last)
    return _dt.date(year, month, min(start.day, last))


def _shift_weekend(day, weekend, weekend_days):
    if weekend == "keep":
        return day
    step = _dt.timedelta(days=1 if weekend == "next" else -1)
    while day.isoweekday() in weekend_days:
        day += step
    return day


def split_amount(total_fils, cheques, rounding="first", whole_dirhams=True):
    """Split a total into `cheques` amounts (in fils) that add up exactly.

    Every cheque gets the same amount, in whole dirhams if whole_dirhams; what
    is left over (less than one dirham per cheque) goes on the first or the
    last cheque.
    """
    if rounding not in ("first", "last"):
        raise ScheduleError("rounding must be 'first' or 'last'")
    unit = 100 if whole_dirhams else 1
    base = total_fils // (cheques * unit) * unit
    rest = total_fils - base * cheques
    amounts = [base] * cheques
    amounts[0 if rounding == "first" else -1] += rest
    return amounts


def _row(no, kind, due, date, fils, hundred, use_and, covers_from=None, covers_to=None):
    return {
        "no": no,
        "kind": kind,
        "date": date.isoformat(),
        "weekday": WEEKDAYS_EN[date.isoweekday() - 1],
        "weekday_ar": WEEKDAYS_AR[date.isoweekday() - 1],
        "moved_from": due.isoformat() if date != due else None,
        "amount_fils": fils,
        "amount": format_aed(fils),
        "words_en": words_en(fils, use_and=use_and),
        "words_ar": words_ar(fils, hundred=hundred),
        "covers_from": covers_from.isoformat() if covers_from else None,
        "covers_to": covers_to.isoformat() if covers_to else None,
    }


def schedule(rent, start, cheques=4, term_months=12, rounding="first", whole_dirhams=True,
             month_end="clamp", weekend="keep", weekend_days=UAE_WEEKEND,
             deposit=None, deposit_date=None, hundred="مائة", use_and=True):
    """Make a rent cheque schedule.

    rent: rent for the whole term in dirhams, as an int or a string
        ("120000", "120,000.50"). term_months: length of the tenancy, 1-24.
    start: first day of the tenancy, a date or "YYYY-MM-DD".
    cheques: 1-12. If they divide the term into whole months, cheques fall on
        the same day of the month; if not, they are spaced by days.
    rounding: 'first' or 'last' cheque takes the odd dirhams and fils.
    weekend: 'keep' the dates, or move a cheque that falls on a weekend day to
        the 'next' or 'previous' working day. Public holidays are not known.
    weekend_days: ISO weekday numbers, Monday=1 ... Sunday=7.
    deposit: optional security deposit, shown on its own row (no 0).
    """
    total = to_fils(rent)
    if total <= 0:
        raise AmountError("rent must be more than zero")
    start = _parse_date(start, "start")
    if isinstance(cheques, bool) or not isinstance(cheques, int) or not 1 <= cheques <= 12:
        raise ScheduleError("cheques must be a whole number from 1 to 12")
    if isinstance(term_months, bool) or not isinstance(term_months, int) or not 1 <= term_months <= 24:
        raise ScheduleError("term_months must be a whole number from 1 to 24")
    if weekend not in ("keep", "next", "previous"):
        raise ScheduleError("weekend must be 'keep', 'next' or 'previous'")
    weekend_days = tuple(sorted(set(weekend_days)))
    if any(isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 7 for d in weekend_days):
        raise ScheduleError("weekend_days are ISO weekday numbers 1-7")
    if len(weekend_days) == 7:
        raise ScheduleError("at least one day of the week must be a working day")
    if total < cheques:
        raise AmountError("rent is smaller than one fils per cheque")

    end = add_months(start, term_months, month_end)
    if term_months % cheques == 0:
        spacing = "months"
        dues = [add_months(start, term_months // cheques * i, month_end) for i in range(cheques)]
    else:
        spacing = "days"
        days = (end - start).days
        dues = [start + _dt.timedelta(days=(2 * i * days + cheques) // (2 * cheques))
                for i in range(cheques)]
    amounts = split_amount(total, cheques, rounding, whole_dirhams)

    rows = []
    for i, (due, fils) in enumerate(zip(dues, amounts)):
        until = dues[i + 1] if i + 1 < cheques else end
        date = _shift_weekend(due, weekend, weekend_days)
        rows.append(_row(i + 1, "rent", due, date, fils, hundred, use_and,
                         covers_from=due, covers_to=until - _dt.timedelta(days=1)))

    deposit_row = None
    deposit_fils = 0
    if deposit not in (None, "", 0):
        deposit_fils = to_fils(deposit)
        if deposit_fils:
            due = _parse_date(deposit_date, "deposit_date") if deposit_date else start
            date = _shift_weekend(due, weekend, weekend_days)
            deposit_row = _row(0, "deposit", due, date, deposit_fils, hundred, use_and)

    if sum(r["amount_fils"] for r in rows) != total:  # pragma: no cover - guarded by split_amount
        raise ScheduleError("internal error: cheques do not add up")

    return {
        "rent_fils": total,
        "rent": format_aed(total),
        "cheques": cheques,
        "term_months": term_months,
        "start": start.isoformat(),
        "end": (end - _dt.timedelta(days=1)).isoformat(),
        "spacing": spacing,
        "rounding": rounding,
        "weekend": weekend,
        "weekend_days": list(weekend_days),
        "rows": rows,
        "deposit": deposit_row,
        "total_fils": total + deposit_fils,
        "total": format_aed(total + deposit_fils),
    }


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

CSV_COLUMNS = ["no", "kind", "date", "weekday", "amount_aed", "words_en", "words_ar",
               "covers_from", "covers_to", "moved_from"]


def _csv_field(value):
    text = "" if value is None else str(value)
    if any(c in text for c in ',"\r\n'):
        text = '"' + text.replace('"', '""') + '"'
    return text


def to_csv(result, bom=True):
    """The schedule as CSV text (deposit first, then the cheques).

    bom=True starts the text with a byte-order mark so spreadsheet programs
    open the Arabic column as UTF-8.
    """
    rows = ([result["deposit"]] if result["deposit"] else []) + result["rows"]
    lines = [",".join(CSV_COLUMNS)]
    for r in rows:
        values = {
            "no": r["no"], "kind": r["kind"], "date": r["date"], "weekday": r["weekday"],
            "amount_aed": "%d.%02d" % divmod(r["amount_fils"], 100),
            "words_en": r["words_en"], "words_ar": r["words_ar"],
            "covers_from": r["covers_from"], "covers_to": r["covers_to"],
            "moved_from": r["moved_from"],
        }
        lines.append(",".join(_csv_field(values[c]) for c in CSV_COLUMNS))
    return ("﻿" if bom else "") + "\r\n".join(lines) + "\r\n"


def _ics_text(text):
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _fold(line):
    """Fold a content line at 75 octets (RFC 5545 section 3.1)."""
    out = []
    current = ""
    size = 0
    limit = 75
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > limit:
            out.append(current)
            current = " "
            size = 1
            limit = 75
        current += ch
        size += n
    out.append(current)
    return "\r\n".join(out)


def to_ics(result, stamp, reminder_days=3, title="Rent cheque"):
    """The schedule as an iCalendar file: one all-day event per cheque.

    stamp: the creation time for DTSTAMP, as 'YYYYMMDDTHHMMSSZ' (UTC). It is
    passed in so the same schedule always gives the same file.
    reminder_days: an alert this many days before; 0 for none.
    """
    if not (isinstance(stamp, str) and len(stamp) == 16 and stamp[8] == "T" and stamp.endswith("Z")
            and stamp[:8].isdigit() and stamp[9:15].isdigit()):
        raise ScheduleError("stamp must look like 20270101T090000Z")
    if isinstance(reminder_days, bool) or not isinstance(reminder_days, int) or not 0 <= reminder_days <= 60:
        raise ScheduleError("reminder_days must be a whole number from 0 to 60")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Taza//dubai-rent-cheques//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    rows = ([result["deposit"]] if result["deposit"] else []) + result["rows"]
    n = result["cheques"]
    for r in rows:
        day = _dt.date.fromisoformat(r["date"])
        if r["kind"] == "deposit":
            summary = "Security deposit: AED " + r["amount"]
            detail = [r["words_en"], r["words_ar"]]
        else:
            summary = "%s %d of %d: AED %s" % (title, r["no"], n, r["amount"])
            detail = [r["words_en"], r["words_ar"],
                      "Covers %s to %s" % (r["covers_from"], r["covers_to"])]
        if r["moved_from"]:
            detail.append("Moved from %s (weekend)" % r["moved_from"])
        uid = "%s-%s-%d-%d@dubai-rent-cheques" % (r["date"], r["kind"], r["no"], r["amount_fils"])
        lines += [
            "BEGIN:VEVENT",
            "UID:" + uid,
            "DTSTAMP:" + stamp,
            "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + (day + _dt.timedelta(days=1)).strftime("%Y%m%d"),
            "SUMMARY:" + _ics_text(summary),
            "DESCRIPTION:" + _ics_text("\n".join(detail)),
            "TRANSP:TRANSPARENT",
        ]
        if reminder_days:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P%dD" % reminder_days,
                      "DESCRIPTION:" + _ics_text(summary), "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
