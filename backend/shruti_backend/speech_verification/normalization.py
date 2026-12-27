"""Conservative, contextual screens; no ASR observation is a speech verdict."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

ALGORITHM = "contextual-claim-screen-v1"
EN = {
    x: i
    for i, x in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ]
    )
}
EN.update(
    {
        x: i * 10
        for i, x in enumerate(
            [
                "twenty",
                "thirty",
                "forty",
                "fifty",
                "sixty",
                "seventy",
                "eighty",
                "ninety",
            ],
            2,
        )
    }
)
HI = {
    x: i
    for i, x in enumerate(
        [
            "शून्य",
            "एक",
            "दो",
            "तीन",
            "चार",
            "पाँच",
            "छह",
            "सात",
            "आठ",
            "नौ",
            "दस",
            "ग्यारह",
            "बारह",
            "तेरह",
            "चौदह",
            "पंद्रह",
            "सोलह",
            "सत्रह",
            "अठारह",
            "उन्नीस",
            "बीस",
            "इक्कीस",
            "बाईस",
            "तेईस",
            "चौबीस",
            "पच्चीस",
            "छब्बीस",
            "सत्ताईस",
            "अट्ठाईस",
            "उनतीस",
            "तीस",
            "इकतीस",
            "बत्तीस",
            "तैंतीस",
            "चौंतीस",
            "पैंतीस",
            "छत्तीस",
            "सैंतीस",
            "अड़तीस",
            "उनतालीस",
            "चालीस",
            "इकतालीस",
            "बयालीस",
            "तैंतालीस",
            "चवालीस",
            "पैंतालीस",
            "छियालीस",
            "सैंतालीस",
            "अड़तालीस",
            "उनचास",
            "पचास",
            "इक्यावन",
            "बावन",
            "तिरपन",
            "चौवन",
            "पचपन",
            "छप्पन",
            "सत्तावन",
            "अट्ठावन",
            "उनसठ",
            "साठ",
            "इकसठ",
            "बासठ",
            "तिरसठ",
            "चौंसठ",
            "पैंसठ",
            "छियासठ",
            "सड़सठ",
            "अड़सठ",
            "उनहत्तर",
            "सत्तर",
            "इकहत्तर",
            "बहत्तर",
            "तिहत्तर",
            "चौहत्तर",
            "पचहत्तर",
            "छिहत्तर",
            "सतहत्तर",
            "अठहत्तर",
            "उन्नासी",
            "अस्सी",
            "इक्यासी",
            "बयासी",
            "तिरासी",
            "चौरासी",
            "पचासी",
            "छियासी",
            "सतासी",
            "अट्ठासी",
            "नवासी",
            "नब्बे",
            "इक्यानवे",
            "बानवे",
            "तिरानवे",
            "चौरानवे",
            "पंचानवे",
            "छियानवे",
            "सत्तानवे",
            "अट्ठानवे",
            "निन्यानवे",
        ]
    )
}
HI.update({"जीरो": 0, "पांच": 5, "छः": 6, "छह": 6, "सौ": 100, "पन्द्रह": 15, "अठाईस": 28})
SMALL = EN | HI
SCALES = {
    "thousand": 1000,
    "हजार": 1000,
    "हज़ार": 1000,
    "lakh": 100000,
    "lac": 100000,
    "लाख": 100000,
    "million": 1000000,
    "crore": 10000000,
    "करोड़": 10000000,
    "करोड": 10000000,
    "कोटी": 10000000,
    "billion": 1000000000,
}
MONTHS = {
    x: n
    for n, x in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        1,
    )
}
MONTHS.update(
    {
        x: n
        for n, x in enumerate(
            [
                "जनवरी",
                "फरवरी",
                "मार्च",
                "अप्रैल",
                "मई",
                "जून",
                "जुलाई",
                "अगस्त",
                "सितंबर",
                "अक्टूबर",
                "नवंबर",
                "दिसंबर",
            ],
            1,
        )
    }
)
MONTHS.update({"फ़रवरी": 2, "सितम्बर": 9, "अक्तूबर": 10, "नवम्बर": 11, "दिसम्बर": 12})
CURRENCIES = {
    "₹": "INR",
    "inr": "INR",
    "rs": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "रुपये": "INR",
    "रुपए": "INR",
    "रुपया": "INR",
    "रुपयाें": "INR",
    "$": "USD",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "डॉलर": "USD",
    "€": "EUR",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
}
UNITS = {
    "km": "km",
    "kilometer": "km",
    "kilometers": "km",
    "kilometre": "km",
    "kilometres": "km",
    "किलोमीटर": "km",
    "किमी": "km",
    "m": "m",
    "meter": "m",
    "meters": "m",
    "metre": "m",
    "metres": "m",
    "मीटर": "m",
    "cm": "cm",
    "centimetre": "cm",
    "centimeters": "cm",
    "centimetres": "cm",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "किलोग्राम": "kg",
    "किलो": "kg",
    "g": "g",
    "gram": "g",
    "grams": "g",
    "ग्राम": "g",
    "mg": "mg",
    "litre": "L",
    "litres": "L",
    "liter": "L",
    "liters": "L",
    "लीटर": "L",
    "l": "L",
    "km/h": "km/h",
    "mph": "mph",
    "°c": "C",
    "°f": "F",
    "mw": "MW",
    "gw": "GW",
    "kwh": "kWh",
    "tonne": "tonne",
    "tonnes": "tonne",
}
PERCENT = {
    "%": "%",
    "percent": "%",
    "per cent": "%",
    "प्रतिशत": "%",
    "फ़ीसदी": "%",
    "फीसदी": "%",
}


def norm(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in s)


def lex(text):
    """Token offsets in original text; preserve internal punctuation of literals."""
    result = []
    for m in re.finditer(r"\S+", text):
        value = m.group()
        start, end = m.start(), m.end()
        while value and value[0] in "\"'“”‘’([{":
            value = value[1:]
            start += 1
        while value and value[-1] in "\"'“”‘’)]}।!?,;:.":
            value = value[:-1]
            end -= 1
        if value:
            result.append((norm(value), start, end))
    return result


def number(s):
    s = " ".join(norm(s).strip().split())
    if not s or len(s) > 250:
        return None
    neg = False
    for prefix in ("minus ", "negative ", "ऋण ", "माइनस ", "-", "−"):
        if s.startswith(prefix):
            neg = True
            s = s[len(prefix) :].strip()
            break

    def literal(x):
        if not re.fullmatch(r"\d{1,18}(?:,\d{1,3})*(?:\.\d{1,10})?", x):
            return None
        if "," in x:
            whole = x.split(".")[0]
            if not (
                re.fullmatch(r"\d{1,3}(?:,\d{3})+", whole)
                or re.fullmatch(r"\d{1,2}(?:,\d{2})*,\d{3}", whole)
            ):
                return None
        try:
            return Decimal(x.replace(",", ""))
        except InvalidOperation:
            return None

    exact = literal(s)
    if exact is not None:
        return -exact if neg else exact
    tokens = s.replace("-", " ").split()
    if len(tokens) > 30:
        return None
    # Decimal words are positional digits; optional final scale supports 1 point 5 lakh.
    for point in ("point", "decimal", "दशमलव"):
        if point in tokens:
            p = tokens.index(point)
            if not p or p == len(tokens) - 1:
                return None
            after = tokens[p + 1 :]
            scale = 1
            if after[-1] in SCALES:
                scale = SCALES[after.pop()]
            if not after:
                return None
            digits = []
            for t in after:
                v = int(t) if re.fullmatch(r"\d", t) else SMALL.get(t)
                if v is None or not 0 <= v <= 9:
                    return None
                digits.append(str(v))
            n = number(" ".join(tokens[:p]))
            if n is None or n < 0 or n != n.to_integral_value():
                return None
            d = (n + Decimal("0." + "".join(digits))) * scale
            return -d if neg else d
    total = Decimal(0)
    running = None
    prev_kind = None
    last_scale = float("inf")
    for t in tokens:
        if t in ("and", "और"):
            if prev_kind not in ("hundred", "scale"):
                return None
            continue
        if t in SCALES:
            scale = SCALES[t]
            if running is None or scale >= last_scale:
                return None
            total += running * scale
            running = None
            last_scale = scale
            prev_kind = "scale"
            continue
        if t in ("hundred", "सौ"):
            if running is None or prev_kind != "small" or running < 1 or running > 9:
                return None
            running *= 100
            prev_kind = "hundred"
            continue
        v = literal(t)
        if v is None and t in SMALL:
            v = Decimal(SMALL[t])
        if v is None:
            return None
        if running is None:
            running = v
        elif prev_kind == "hundred" and v < 100 or prev_kind == "tens" and v < 10:
            running += v
        else:
            return None
        prev_kind = (
            "tens" if v in range(20, 100, 10) else "small" if v < 10 else "literal"
        )
    if running is None and prev_kind != "scale":
        return None
    d = total + (running or 0)
    return -d if neg else d


def num_unit(s, units):
    text = " ".join(norm(s).strip().split())
    for key in sorted(units, key=len, reverse=True):
        suffix = re.search(r"(?<![^\W\d])" + re.escape(key) + r"$", text)
        if suffix:
            value = number(text[: suffix.start()].strip())
            if value is not None:
                return value, units[key]
        if text.startswith(key) and (
            len(text) == len(key) or not text[len(key)].isalpha()
        ):
            value = number(text[len(key) :].strip())
            if value is not None:
                return value, units[key]
    v = number(text)
    return (v, None) if v is not None else (None, None)


def canonical_date(s, order):
    s = " ".join(norm(s).split())
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    args = None
    if m:
        args = tuple(map(int, m.groups()))
    else:
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if m:
            a, b, y = map(int, m.groups())
            if order == "dmy" or (order is None and a > 12):
                args = (y, b, a)
            elif order == "mdy" or (order is None and b > 12) or a == b:
                args = (y, a, b)
        else:
            tokens = s.replace(",", " ").split()
            for i, t in enumerate(tokens):
                if t not in MONTHS:
                    continue
                day = number(" ".join(tokens[:i]))
                year = number(" ".join(tokens[i + 1 :]))
                if day is None and i == 0 and len(tokens) > 2:
                    day = number(tokens[1])
                    year = number(" ".join(tokens[2:]))
                if (
                    day is not None
                    and year is not None
                    and day == day.to_integral_value()
                    and year == year.to_integral_value()
                    and 1000 <= year <= 9999
                ):
                    args = (int(year), MONTHS[t], int(day))
    try:
        return date(*args).isoformat() if args else None
    except (ValueError, TypeError):
        return None


def canonical_time(s):
    s = " ".join(norm(s).split())
    suffix = re.search(r"\s*([ap])\.?m\.?$", s)
    ap = suffix.group(1) if suffix else None
    if suffix:
        s = s[: suffix.start()].strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
    if m:
        h, minute, sec = (int(v or 0) for v in m.groups())
    else:
        if not ap:
            return None
        v = number(s.removesuffix(" o'clock"))
        if v is not None and v == v.to_integral_value() and 1 <= v <= 12:
            h, minute, sec = int(v), 0, 0
        else:
            terms = s.split()
            possibilities = set()
            for cut in range(1, len(terms)):
                hours = number(" ".join(terms[:cut]))
                mins = number(" ".join(terms[cut:]))
                if (
                    hours is not None
                    and mins is not None
                    and hours == hours.to_integral_value()
                    and mins == mins.to_integral_value()
                    and 1 <= hours <= 12
                    and 0 <= mins < 60
                ):
                    possibilities.add((int(hours), int(mins), 0))
            if len(possibilities) != 1:
                return None
            h, minute, sec = possibilities.pop()
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap == "p" else 0)
    if not (0 <= h < 24 and 0 <= minute < 60 and 0 <= sec < 60):
        return None
    return f"{h:02d}:{minute:02d}:{sec:02d}"


def identifier(s):
    s = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in unicodedata.normalize("NFKC", s)
    ).strip()
    if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._/-]*[A-Za-z0-9])?", s):
        return s
    vals = []
    for t in s.casefold().split():
        if re.fullmatch(r"[0-9]", t):
            vals.append(t)
        elif t in SMALL and 0 <= SMALL[t] <= 9:
            vals.append(str(SMALL[t]))
        else:
            return None
    return "".join(vals) if vals else None


def canonical(s, kind, order=None):
    if kind in ("number", "statistic"):
        return (number(s), None)
    if kind in ("currency", "percentage", "measurement"):
        return num_unit(
            s,
            {"currency": CURRENCIES, "percentage": PERCENT, "measurement": UNITS}[kind],
        )
    if kind == "identifier":
        return identifier(s), None
    if kind == "date":
        return canonical_date(s, order), None
    if kind == "time":
        return canonical_time(s), None
    if kind == "acronym":
        t = norm(s).replace(".", "").replace(" ", "")
        return (t if t.isalpha() else None), None
    if kind == "meaning":
        return None, None
    # Literal names/quotations are only compared in the approved narration language.
    t = " ".join(x[0] for x in lex(s))
    return (t or None), None


def contextual(script, binding, text):
    """Find one locally anchored candidate, never a global number search."""
    start = script.find(binding)
    if start < 0 or script.find(binding, start + 1) >= 0:
        return None, "ambiguous_script_anchor"
    end = start + len(binding)
    st = lex(script)
    tt = lex(text)
    touch = [i for i, (_, a, b) in enumerate(st) if a < end and start < b]
    if not touch:
        return None, "ambiguous_script_anchor"
    # Bind whole lexemes except punctuation; do not accept numeric substrings.
    first, last = touch[0], touch[-1]
    if st[first][1] < start or st[last][2] > end:
        return None, "partial_script_token"
    left = [w[0] for w in st[max(0, first - 4) : first]]
    right = [w[0] for w in st[last + 1 : last + 5]]
    words = [w[0] for w in tt]
    if len(words) > 10000:
        return None, "transcript_context_limit"
    choices = {}
    for l in range(1, len(left) + 1) if left else [0]:
        starts = (
            [i + l for i in range(len(words) - l + 1) if words[i : i + l] == left[-l:]]
            if l
            else [0]
        )
        if len(starts) > 100:
            continue
        for r in range(1, len(right) + 1) if right else [0]:
            ends = (
                [i for i in range(len(words) - r + 1) if words[i : i + r] == right[:r]]
                if r
                else [len(words)]
            )
            if len(ends) > 100:
                continue
            for a in starts:
                for b in ends:
                    if a <= b and b - a <= 30:
                        choices[a, b] = max(choices.get((a, b), 0), l + r)
    if not choices:
        return None, "context_not_found"
    top = max(choices.values())
    winners = [k for k, v in choices.items() if v == top]
    if len(winners) != 1:
        return None, "multiple_context_matches"
    a, b = winners[0]
    if not a < b:
        return {"observed": "", "start": None, "end": None}, "possible_omission"
    lo, hi = tt[a][1], tt[b - 1][2]
    return {"observed": text[lo:hi], "start": lo, "end": hi}, "context_match"


def serial(v):
    return format(v, "f") if isinstance(v, Decimal) else v


def screen(script, claim, transcript, date_order=None):
    kind = claim["kind"]
    binding = claim["binding"]
    expected, unit = canonical(claim.get("value") or binding, kind, date_order)
    rendering, runit = canonical(binding, kind, date_order)
    # Narration language supplies approved literal entity spelling. Numeric
    # meaning comes from approved canonical source value and source unit.
    if kind in {
        "name",
        "location",
        "organization",
        "quote",
        "acronym",
        "other",
        "technical_term",
        "qualification",
    }:
        expected, unit = rendering, runit
    if kind in {"currency", "percentage", "measurement"}:
        source, source_unit = canonical(claim.get("excerpt", binding), kind, date_order)
        unit = claim.get("unit") or unit or source_unit or runit
        if expected is None:
            expected = source
    evidence, reason = contextual(script, binding, transcript)
    result = {
        "claim_key": claim["key"],
        "kind": kind,
        "expected": serial(expected),
        "unit": unit,
        "binding": binding,
        "observed": None,
        "observed_normalized": None,
        "observed_unit": None,
        "span": None,
        "status": "transcription_uncertainty",
        "reason": reason,
    }
    if expected is None or (
        kind in {"currency", "percentage", "measurement"} and not unit
    ):
        result.update(
            status="ambiguous_source", reason="expected_value_or_unit_unresolved"
        )
        return result
    if (
        rendering is None
        or rendering != expected
        or (runit is not None and runit != unit)
    ):
        result.update(
            status="ambiguous_source",
            reason="approved_rendering_not_normalized_to_source",
        )
        return result
    if evidence is None:
        return result
    result.update(
        observed=evidence["observed"],
        span=[evidence["start"], evidence["end"]]
        if evidence["start"] is not None
        else None,
    )
    if reason == "possible_omission":
        result.update(status="potential_discrepancy")
        return result
    actual, actualunit = canonical(evidence["observed"], kind, date_order)
    result.update(observed_normalized=serial(actual), observed_unit=actualunit)
    if actual is None or (unit and actualunit is None):
        result.update(reason="observed_value_or_unit_unresolved")
        return result
    # Numerical match with differing currency/measurement units must fail screening.
    result.update(
        status="screening_passed"
        if actual == expected and actualunit == unit
        else "potential_discrepancy",
        reason="contextual_normalized_match"
        if actual == expected and actualunit == unit
        else "contextual_value_or_unit_difference",
    )
    return result
