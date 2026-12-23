"""UAE dirham amounts in English and Arabic words.

Amounts are handled as whole fils (1 dirham = 100 fils), never as floats.
The JavaScript twin is js/src/words.js; both must give identical output
for every case in tests/amounts.json.
"""

MAX_FILS = 999_999_999_999_99  # 999,999,999,999.99 dirhams

ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"


class AmountError(ValueError):
    """Raised for an amount that cannot be read or is out of range."""


# ---------------------------------------------------------------------------
# Reading amounts
# ---------------------------------------------------------------------------

def _normalise_digits(text):
    out = []
    for ch in text:
        if ch in ARABIC_DIGITS:
            out.append(str(ARABIC_DIGITS.index(ch)))
        elif ch in PERSIAN_DIGITS:
            out.append(str(PERSIAN_DIGITS.index(ch)))
        elif ch == "٫":  # Arabic decimal separator
            out.append(".")
        elif ch == "٬":  # Arabic thousands separator
            out.append(",")
        else:
            out.append(ch)
    return "".join(out)


def to_fils(amount):
    """Read an amount in dirhams and return whole fils.

    Accepts an int (dirhams), or a string such as "120000", "120,000.50",
    "AED 1,500", "١٢٠٠٠٠". Floats are refused: pass a string instead.
    """
    if isinstance(amount, bool):
        raise AmountError("amount must be a number of dirhams, not a boolean")
    if isinstance(amount, int):
        if amount < 0:
            raise AmountError("amount must not be negative")
        fils = amount * 100
        if fils > MAX_FILS:
            raise AmountError("amount is above 999,999,999,999.99")
        return fils
    if isinstance(amount, float):
        raise AmountError("pass the amount as a string, e.g. '1500.50', not a float")
    if not isinstance(amount, str):
        raise AmountError("amount must be an int or a string")
    text = _normalise_digits(amount).strip()
    for prefix in ("AED", "aed", "Dhs", "DHS", "dhs", "Dh", "dh", "د.إ", "درهم"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
        if text.endswith(prefix):
            text = text[: -len(prefix)].strip()
    text = text.replace(" ", "").replace(" ", "").replace(" ", "")
    if not text:
        raise AmountError("empty amount")
    whole, dot, frac = text.partition(".")
    if "," in whole:
        groups = whole.split(",")
        if not (1 <= len(groups[0]) <= 3) or any(len(g) != 3 for g in groups[1:]):
            raise AmountError("thousands separators are misplaced: %r" % amount)
        whole = "".join(groups)
    if not whole.isdigit() or not whole.isascii():
        raise AmountError("not an amount: %r" % amount)
    if dot:
        if not frac or len(frac) > 2 or not frac.isdigit() or not frac.isascii():
            raise AmountError("fils must be one or two digits: %r" % amount)
        frac = (frac + "0")[:2]
    else:
        frac = "00"
    fils = int(whole) * 100 + int(frac)
    if fils > MAX_FILS:
        raise AmountError("amount is above 999,999,999,999.99")
    return fils


def format_aed(fils):
    """12500050 -> '125,000.50'."""
    _check_fils(fils)
    return "{:,}.{:02d}".format(fils // 100, fils % 100)


def _check_fils(fils):
    if isinstance(fils, bool) or not isinstance(fils, int):
        raise AmountError("fils must be an int")
    if fils < 0 or fils > MAX_FILS:
        raise AmountError("fils out of range")


def _check_int(n):
    if isinstance(n, bool) or not isinstance(n, int):
        raise AmountError("number must be an int")
    if n < 0 or n > 999_999_999_999:
        raise AmountError("number must be between 0 and 999,999,999,999")


# ---------------------------------------------------------------------------
# English
# ---------------------------------------------------------------------------

_EN_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_EN_SCALES = [(1_000_000_000, "billion"), (1_000_000, "million"), (1_000, "thousand")]


def _en_below_100(n):
    if n < 20:
        return _EN_ONES[n]
    tens, ones = divmod(n, 10)
    return _EN_TENS[tens] + ("-" + _EN_ONES[ones] if ones else "")


def _en_below_1000(n, use_and):
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        parts.append(_EN_ONES[hundreds] + " hundred")
    if rest:
        if hundreds and use_and:
            parts.append("and")
        parts.append(_en_below_100(rest))
    return " ".join(parts)


def number_en(n, use_and=True):
    """Whole number in English words, British style by default.

    number_en(1501) -> 'one thousand five hundred and one'
    number_en(1501, use_and=False) -> 'one thousand five hundred one'
    """
    _check_int(n)
    if n == 0:
        return "zero"
    parts = []
    rest = n
    for size, name in _EN_SCALES:
        count, rest = divmod(rest, size)
        if count:
            parts.append(_en_below_1000(count, use_and) + " " + name)
    if rest:
        if parts and rest < 100 and use_and:
            parts.append("and")
        parts.append(_en_below_1000(rest, use_and))
    return " ".join(parts)


def _title(text):
    return " ".join(word if word == "and" else
                    "-".join(w[:1].upper() + w[1:] for w in word.split("-"))
                    for word in text.split(" "))


def words_en(fils, use_and=True, case="sentence", only=True):
    """Amount in English words for a cheque.

    words_en(150050) -> 'One thousand five hundred dirhams and fifty fils only'
    case: 'sentence', 'title' (One Thousand Five Hundred Dirhams ...) or 'upper'.
    """
    _check_fils(fils)
    dirhams, f = divmod(fils, 100)
    parts = []
    if dirhams or not f:
        parts.append(number_en(dirhams, use_and) + (" dirham" if dirhams == 1 else " dirhams"))
    if f:
        if parts:
            parts.append("and")
        parts.append(number_en(f, use_and) + " fils")
    if only:
        parts.append("only")
    text = " ".join(parts)
    if case == "sentence":
        return text[:1].upper() + text[1:]
    if case == "title":
        return _title(text)
    if case == "upper":
        return text.upper()
    raise AmountError("case must be 'sentence', 'title' or 'upper'")


# ---------------------------------------------------------------------------
# Arabic
# ---------------------------------------------------------------------------
# All words are in the nominative (raf'), as written after "فقط" on a cheque.
# The counted nouns here (درهم، فلس، ألف، مليون، مليار) are all masculine, so
# 3-10 take the feminine-looking form with ta marbuta (ثلاثة دراهم) and 13-19
# do so in their first part only (ثلاثة عشر درهماً).

_AR_UNITS = ["", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة"]
_AR_TEENS_FIRST = ["", "أحد", "اثنا", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
_AR_TENS = ["", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]

# hundreds, by spelling: 'مائة' (the spelling on UAE federal laws and most
# bank forms) or 'مئة' (the spelling the Arabic language academies prefer).
_AR_HUNDREDS = {
    "مائة": ["", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة", "ستمائة", "سبعمائة",
             "ثمانمائة", "تسعمائة"],
    "مئة": ["", "مئة", "مئتان", "ثلاثمئة", "أربعمئة", "خمسمئة", "ستمئة", "سبعمئة",
            "ثمانمئة", "تسعمئة"],
}

# noun forms: singular (after 1, and genitive after 100/1000), dual nominative,
# dual in construct (before another noun), plural (after 3-10),
# accusative singular (after 11-99)
NOUNS = {
    "dirham": {"sing": "درهم", "dual": "درهمان", "plural": "دراهم", "acc": "درهماً"},
    "fils": {"sing": "فلس", "dual": "فلسان", "plural": "فلوس", "acc": "فلساً"},
    "thousand": {"sing": "ألف", "dual": "ألفان", "construct": "ألفا", "plural": "آلاف", "acc": "ألفاً"},
    "million": {"sing": "مليون", "dual": "مليونان", "construct": "مليونا", "plural": "ملايين",
                "acc": "مليوناً"},
    "billion": {"sing": "مليار", "dual": "ملياران", "construct": "مليارا", "plural": "مليارات",
                "acc": "ملياراً"},
}

_AR_SCALES = [(1_000_000_000, "billion"), (1_000_000, "million"), (1_000, "thousand")]


def _ar_below_100(n):
    if n <= 10:
        return _AR_UNITS[n]
    if n < 20:
        return _AR_TEENS_FIRST[n - 10] + " عشر"
    tens, ones = divmod(n, 10)
    if ones:
        return _AR_UNITS[ones] + " و" + _AR_TENS[tens]
    return _AR_TENS[tens]


def _ar_below_1000(n, hundred, construct):
    """1..999 as a counting number.

    construct=True when a noun follows directly (مائتا ألف، مائتا درهم).
    """
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        word = _AR_HUNDREDS[hundred][hundreds]
        if hundreds == 2 and construct and not rest:
            word = word[:-1]  # مائتان -> مائتا
        parts.append(word)
    if rest:
        parts.append(_ar_below_100(rest))
    return " و".join(parts)


def _ar_counted(count, noun, hundred, followed):
    """`count` of `noun` (count 1..999), e.g. ثلاثة آلاف، أحد عشر ألفاً، مائة ألف.

    followed=True when another noun comes straight after this one (the
    currency name), which puts the noun in construct: أحد عشر ألف درهم,
    ألفا درهم.
    """
    forms = NOUNS[noun]
    if count == 1:
        return forms["sing"]
    if count == 2:
        return forms["construct"] if followed else forms["dual"]
    rest = count % 100
    number = _ar_below_1000(count, hundred, construct=(rest == 0))
    if rest == 0:
        return number + " " + forms["sing"]
    if rest <= 2:
        # 101, 102, 201 ... : the noun follows the hundreds and the one or two
        # is added after it: مائة ألف وألف، مائتا ألف وألفان.
        head = _ar_below_1000(count - rest, hundred, construct=True) + " " + forms["sing"]
        tail = forms["sing"] if rest == 1 else (forms["construct"] if followed else forms["dual"])
        return head + " و" + tail
    if rest <= 10:
        return number + " " + forms["plural"]
    return number + " " + (forms["sing"] if followed else forms["acc"])


def number_ar(n, hundred="مائة"):
    """Whole number in Arabic words, nominative, masculine counting form.

    number_ar(2000) -> 'ألفان'; number_ar(1500) -> 'ألف وخمسمائة'
    """
    _check_int(n)
    if hundred not in _AR_HUNDREDS:
        raise AmountError("hundred must be 'مائة' or 'مئة'")
    if n == 0:
        return "صفر"
    parts = []
    rest = n
    for size, name in _AR_SCALES:
        count, rest = divmod(rest, size)
        if count:
            parts.append(_ar_counted(count, name, hundred, followed=False))
    if rest:
        parts.append(_ar_below_1000(rest, hundred, construct=False))
    return " و".join(parts)


def _ar_amount(n, noun, hundred):
    """n (>=1) of a currency noun, with the noun in the form the number needs."""
    forms = NOUNS[noun]
    if n == 1:
        return forms["sing"] + " واحد"
    if n == 2:
        return forms["dual"]
    rest = n % 100
    if rest == 0:
        # the amount ends in a hundred, thousand, million or billion: the
        # currency follows it in the genitive singular, and a dual before it
        # loses its nun (مائتا درهم، ألفا درهم، مائتا ألف درهم).
        groups = []
        r = n
        for size, name in _AR_SCALES:
            count, r = divmod(r, size)
            if count:
                groups.append((count, name))
        words = []
        for i, (count, name) in enumerate(groups):
            final = i == len(groups) - 1 and r == 0
            words.append(_ar_counted(count, name, hundred, followed=final))
        if r:
            words.append(_ar_below_1000(r, hundred, construct=True))
        return " و".join(words) + " " + forms["sing"]
    if rest <= 2:
        # 101, 1001, 2502 ...: the currency follows the round part and the one
        # or two dirhams are added after it: مائة درهم ودرهم، ألف درهم ودرهمان.
        head = _ar_amount(n - rest, noun, hundred)
        return head + " و" + (forms["sing"] if rest == 1 else forms["dual"])
    number = number_ar(n, hundred)
    if rest <= 10:
        return number + " " + forms["plural"]
    return number + " " + forms["acc"]


def words_ar(fils, hundred="مائة", only=True):
    """Amount in Arabic words for a cheque.

    words_ar(150050) -> 'فقط ألف وخمسمائة درهم وخمسون فلساً لا غير'
    only=False leaves out the opening فقط and the closing لا غير.
    """
    _check_fils(fils)
    if hundred not in _AR_HUNDREDS:
        raise AmountError("hundred must be 'مائة' or 'مئة'")
    dirhams, f = divmod(fils, 100)
    parts = []
    if dirhams:
        parts.append(_ar_amount(dirhams, "dirham", hundred))
    if f:
        parts.append(_ar_amount(f, "fils", hundred))
    text = " و".join(parts) if parts else "صفر درهم"
    if only:
        text = "فقط " + text + " لا غير"
    return text
