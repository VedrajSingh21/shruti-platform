"""Conservative typed extraction; never infer a missing role or silently round."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

from .models import Assertion, Result, Screen

# Common Hindi cardinal forms used for the pilot, including independent digits.
_HINDI = """शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्नासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे""".split()
NUM = {w: i for i, w in enumerate(_HINDI)}
NUM.update(
    {
        "जीरो": 0,
        "ज़ीरो": 0,
        "सिफर": 0,
        "पांच": 5,
        "छः": 6,
        "छह": 6,
        "छे": 6,
        "पन्द्रह": 15,
        "पैंतालिस": 45,
        "जीरौ": 0,
        "zero": 0,
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
        "fifty": 50,
        "पचास": 50,
    }
)
SCALES = {
    "सौ": 100,
    "हंड्रेड": 100,
    "hundred": 100,
    "हज़ार": 1000,
    "हजार": 1000,
    "हज़ार": 1000,
    "thousand": 1000,
    "लाख": 100000,
    "lakh": 100000,
    "करोड़": 10000000,
    "करोड": 10000000,
    "crore": 10000000,
}
POINT = {"दशमलव", "पॉइंट", "प्वाइंट", "point", "decimal"}
MONTHS = {
    k: i
    for i, group in enumerate(
        [
            "जनवरी january jan",
            "फ़रवरी फरवरी february feb",
            "मार्च march mar",
            "अप्रैल april apr",
            "मई may",
            "जून june jun",
            "जुलाई july jul",
            "अगस्त august aug",
            "सितंबर सितम्बर september sep sept",
            "अक्टूबर october oct",
            "नवंबर नवम्बर november nov",
            "दिसंबर दिसम्बर december dec",
        ],
        1,
    )
    for k in group.split()
}


def canon(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def classify_number(s: str) -> Decimal | None:
    s = canon(s).strip(" ,:।;")
    if re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+|\d{1,3}(?:,\d{2,3})+(?:\.\d+)?)", s):
        # Accept standard Western or Indian grouping only.
        if "," in s:
            integer = s.split(".")[0]
            if not (
                re.fullmatch(r"\d{1,3}(?:,\d{3})+", integer)
                or re.fullmatch(r"\d{1,2}(?:,\d{2})*,\d{3}", integer)
            ):
                return None
        try:
            return Decimal(s.replace(",", ""))
        except InvalidOperation:
            return None
    toks = s.split()
    if not toks:
        return None
    for i, t in enumerate(toks):
        if t in POINT:
            left = classify_number(" ".join(toks[:i])) if i else Decimal(0)
            digits = identifier(" ".join(toks[i + 1 :]))
            return (
                left + Decimal("0." + digits) if left is not None and digits else None
            )
    total = Decimal(0)
    group = None
    last_large = 10**12
    seen_scale = False
    for t in toks:
        if t in NUM or re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", t):
            value = Decimal(NUM[t]) if t in NUM else Decimal(t)
            if group is not None:
                if group >= 100 and group % 100 == 0 and value < 100:
                    group += value
                else:
                    return None
            else:
                group = value
        elif t in SCALES:
            mult = SCALES[t]
            seen_scale = True
            if mult >= last_large:
                return None
            g = group if group is not None else Decimal(1)
            if mult == 100:
                group = g * 100
                continue
            total += g * mult
            group = None
            last_large = mult
        else:
            return None
    return total + (group or Decimal(0)) if group is not None or seen_scale else None


def identifier(s: str) -> str | None:
    s = canon(s).strip(" ,:।;")
    if re.fullmatch(r"[0-9]+", s):
        return s
    pieces = s.split()
    out = []
    for p in pieces:
        if re.fullmatch(r"[0-9]", p):
            out.append(p)
        elif p in NUM and 0 <= NUM[p] <= 9:
            out.append(str(NUM[p]))
        else:
            return None
    return "".join(out) or None


# A candidate is bounded by explicit labels or role anchors. Ambiguous or missing
# text remains unresolved; no expected-value-directed search is performed.
_WORDS = "|".join(
    sorted(map(re.escape, set(NUM) | set(SCALES) | POINT), key=len, reverse=True)
)
_TOKEN = rf"(?:\d+(?:[,\.]\d+)*|\.\d+|{_WORDS})"
_NUMBER = rf"(?<![\w\d]){_TOKEN}(?:\s+{_TOKEN})*(?![\w\d])"
_NUM_RE = re.compile(_NUMBER, re.IGNORECASE)


def _unique(values: list[str]) -> str | None:
    vals = list(dict.fromkeys(values))
    return vals[0] if len(vals) == 1 else None


def _numstr(n: Decimal) -> str:
    return format(n.normalize(), "f")


def _role_windows(text: str, anchors: list[str]) -> list[str]:
    t = canon(text)
    found = []
    # Prefer full contextual anchors over shorter nested anchors; distinct
    # occurrences are retained so opposite values cannot be silently selected.
    for a in sorted(set(canon(a) for a in anchors), key=len, reverse=True):
        if not a:
            continue
        for m in re.finditer(re.escape(a), t):
            if any(m.start() >= p and m.end() <= q for p, q, _ in found):
                continue
            suffix = t[m.end() :]
            suffix = re.split(
                r"[।;!?]|\b(?:but|however)\b|(?: लेकिन | परंतु | मगर )", suffix, maxsplit=1
            )[0]
            found.append((m.start(), m.end(), suffix[:160]))
    return [v for _, _, v in sorted(found)]


def _currency(s: str) -> str | None:
    rupees = r"(?:रुपये|रुपए|रुपया|रुपिया|रुपएँ|रूपये|rupees?|inr|rs\.?)"
    paise = r"(?:पैसे|पैसा|paise)"
    values = []
    # Prefix amount, including one multiplier (e.g. 1.05 लाख).
    for m in re.finditer(rf"(?:₹|\brs\.?|\binr)\s*({_NUMBER})", s):
        n = classify_number(m[1])
        if n is not None:
            values.append(_numstr(n))
    # Suffix currency and optional explicitly paired paise.
    pat = rf"({_NUMBER})\s*{rupees}(?:\s*[,औरand]*\s*({_NUMBER})\s*{paise})?"
    for m in re.finditer(pat, s):
        n = classify_number(m[1])
        sub = classify_number(m[2]) if m[2] else Decimal(0)
        if (
            n is not None
            and sub is not None
            and 0 <= sub < 100
            and sub == sub.to_integral_value()
        ):
            values.append(_numstr(n + sub / 100))
    return _unique(values)


def _measurement(s: str, unit: str | None) -> str | None:
    units = {
        "mg": r"(?:मिलीग्राम|मिलिग्राम|milligrams?|mg)",
        "kg": r"(?:किलोग्राम|किलो ग्राम|किलो|kilograms?|kg)",
    }
    values = []
    for u, p in units.items():
        for m in re.finditer(rf"({_NUMBER})\s*{p}(?![a-z])", s):
            n = classify_number(m[1])
            if n is not None:
                values.append(f"{_numstr(n)} {u}")
    return _unique(values)


def _date(s: str) -> str | None:
    values = []
    for m in re.finditer(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)", s):
        try:
            values.append(date(int(m[3]), int(m[2]), int(m[1])).isoformat())
        except ValueError:
            pass
    months = "|".join(sorted(map(re.escape, MONTHS), key=len, reverse=True))
    for m in re.finditer(rf"({_NUMBER})\s+({months})\s*[,]?\s+({_NUMBER})", s):
        d, y = classify_number(m[1]), classify_number(m[3])
        try:
            if (
                d is not None
                and y is not None
                and d == d.to_integral_value()
                and y == y.to_integral_value()
                and 1000 <= y <= 9999
            ):
                values.append(date(int(y), MONTHS[m[2]], int(d)).isoformat())
        except ValueError:
            pass
    return _unique(values)


def _time(s: str) -> str | None:
    values = []

    def add(h: Decimal | int | None, minute: Decimal | int | None, context: str):
        if (
            h is None
            or minute is None
            or int(h) != h
            or int(minute) != minute
            or not 0 <= minute <= 59
            or not 0 <= h <= 23
        ):
            return
        hour = int(h)
        m = int(minute)
        has_pm = bool(re.search(r"शाम|रात|दोपहर|\bpm\b|\bp\.m\.?", context))
        has_am = bool(re.search(r"सुबह|भोर|\bam\b|\ba\.m\.?", context))
        if has_pm and has_am:
            return
        if 1 <= hour <= 12 and (has_pm or has_am):
            hour = hour % 12 + (12 if has_pm else 0)
        elif hour < 13 and hour != 0:
            return  # explicit daypart needed for 1–12
        values.append(f"{hour:02d}:{m:02d}")

    for m in re.finditer(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", s):
        add(int(m[1]), int(m[2]), s[max(0, m.start() - 22) : m.end() + 15])
    for m in re.finditer(
        rf"({_NUMBER})\s*(?:बजकर|बज के|बजके|बजकर)\s*({_NUMBER})(?:\s*मिनट)?", s
    ):
        add(
            classify_number(m[1]),
            classify_number(m[2]),
            s[max(0, m.start() - 22) : m.end() + 15],
        )
    return _unique(values)


def _id(s: str) -> str | None:
    # Identifier as ordered text, not a numeric magnitude. Consider only
    # the first contiguous number-like group after the role, never currency.
    m = _NUM_RE.search(s)
    if not m:
        return None
    return identifier(m.group())


def screen_assertion(transcript: str, a: Assertion) -> Result:
    # Acronym can itself be the role anchor. Do not use the expected string
    # for extracting other entities; only a fixed acronym representation set.
    t = canon(transcript)
    if a.type == "acronym":
        observed = (
            "EMI"
            if re.search(r"(?<![a-z])(?:emi|e\s+m\s+i|ई\s*एम\s*आई)(?![a-z])", t)
            else None
        )
    else:
        windows = _role_windows(t, a.anchors)
        vals = []
        for s in windows:
            v = {
                "currency": _currency,
                "date": _date,
                "time": _time,
                "identifier": _id,
            }.get(a.type, lambda x: _measurement(x, a.unit))(s)
            if v is not None:
                vals.append(v)
        observed = _unique(vals)
    expected = a.expected
    if a.type in ("currency", "measurement"):
        try:
            expected = _numstr(Decimal(expected)) + (
                f" {a.unit}" if a.type == "measurement" else ""
            )
        except InvalidOperation:
            return Result(
                assertion=a,
                observed=None,
                status="ambiguous_input",
                detail="invalid expected decimal",
            )
    if observed is None:
        status = "unresolved_evaluation"
        detail = "role or exact entity not unambiguously extracted"
    elif observed == expected:
        status = "automated_pass"
        detail = "typed transcript value matches; listening remains required"
    else:
        status = "suspected_mismatch"
        detail = "typed transcript value differs; not a speech-failure verdict"
    return Result(assertion=a, observed=observed, status=status, detail=detail)


def screen(transcript: str, assertions: list[Assertion]) -> Screen:
    rs = [screen_assertion(transcript, a) for a in assertions]
    order = [
        "ambiguous_input",
        "suspected_mismatch",
        "unresolved_evaluation",
        "automated_pass",
    ]
    status = next(
        (v for v in order if any(r.status == v for r in rs)), "unresolved_evaluation"
    )
    return Screen(status=status, results=rs)
