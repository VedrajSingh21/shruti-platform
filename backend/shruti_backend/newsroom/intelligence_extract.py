"""Deterministic extraction; candidates are not facts or a completeness claim."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from .intelligence_contracts import Candidate
from .verification import decimal_value, normalize

# Use Unicode digits; decimal_value converts common localized digit glyphs.
NUM = r"[+−-]?[\d]+(?:,[\d]+)*(?:\.\d+)?"
SCALE = r"(?:\s+(?:thousand|million|billion|lakh|lac|crore|लाख|करोड़|करोड|कोटी))?"
MONEY = rf"(?:[₹$€£]\s*|\b(?:INR|USD|EUR|GBP|Rs\.?)\s+){NUM}{SCALE}|{NUM}{SCALE}\s+(?:rupees?|रुपये|रुपया|रुपयांची|USD|EUR|GBP)\b"
PERCENT = rf"{NUM}\s*(?:%|percent\b|per cent\b|प्रतिशत|टक्के)"
TIME = r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]\.?M\.?)?(?!\d)"
DATE = r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b"
MEASURE = rf"{NUM}\s*(?:km/h|km|kg|mg|cm|mm|kWh|MW|GW|litres?|meters?|metres?|tonnes?|किमी|किलोमीटर|किलोग्राम|मीटर)(?![\w])"
STAT = rf"{NUM}\s+(?:people|persons|residents|voters|votes|students|cases|deaths|injuries|buses|households|jobs|seats|लोग|मतदाता|मामले|बसें)(?![\w])"
ACRONYM = r"\b[A-Z]{2,8}\b"
QUOTE = r'“[^”\n]{1,248}”|"[^"\n]{1,248}"'
NUMBER = rf"(?<![\w.,−+-]){NUM}{SCALE}(?![\w]|[,.]\d)"


def currency_unit(excerpt: str):
    for unit, expression in (
        ("INR", r"₹|\binr\b|\brs\.?\s|rupees?|रुपय"),
        ("USD", r"\busd\b"),
        ("EUR", r"\beur\b|€"),
        ("GBP", r"\bgbp\b|£"),
        ("$", r"\$"),
    ):
        if re.search(expression, excerpt, re.IGNORECASE):
            return unit
    return None


def signed_scaled(text: str):
    s = normalize(text).replace("−", "-")
    sign = -1 if s.startswith("-") else 1
    s = s.lstrip("+-").strip()
    for suffix, factor in (
        ("thousand", 1000),
        ("million", 1000000),
        ("billion", 1000000000),
    ):
        if s.endswith(" " + suffix):
            n = decimal_value(s[: -(len(suffix) + 1)])
            return n * factor * sign if n is not None else None
    n = decimal_value(s)
    return n * sign if n is not None else None


def numeric_literal(excerpt: str, kind: str):
    if kind == "currency":
        normalized = normalize(excerpt)
        normalized = re.sub(
            r"^(?:[₹$€£]\s*|(?:inr|usd|eur|gbp|rs\.?)\s+)", "", normalized
        )
        normalized = re.sub(
            r"\s+(?:rupees?|रुपये|रुपया|रुपयांची|usd|eur|gbp)$", "", normalized
        )
        return signed_scaled(normalized)
    if kind in ("percentage", "measurement", "statistic"):
        found = re.match(NUM, normalize(excerpt))
        return signed_scaled(found.group()) if found else None
    if kind == "number":
        return signed_scaled(excerpt)
    return None


def canonical_number(n: Decimal):
    return format(n.normalize(), "f")


def candidate_for(kind: str, excerpt: str, offset: int) -> Candidate:
    normal = excerpt
    unit = None
    ambiguity = None
    n = numeric_literal(excerpt, kind)
    if n is not None:
        normal = canonical_number(n)
    if kind == "currency":
        unit = currency_unit(excerpt)
    elif kind == "percentage":
        unit = "%"
    elif kind in ("measurement", "statistic"):
        unit = re.sub(r"^" + NUM, "", excerpt).strip()
    elif kind == "date":
        try:
            normal = date.fromisoformat(normalize(excerpt)).isoformat()
        except ValueError:
            ambiguity = "Date format or calendar meaning needs editor review."
    elif kind == "time":
        ambiguity = "Time zone and AM/PM context require editor review."
    if (
        kind in ("currency", "number", "percentage", "measurement", "statistic")
        and n is None
    ):
        ambiguity = "Number formatting or scale needs editor review."
    return Candidate(
        kind=kind,
        excerpt=excerpt,
        normalized=normal,
        unit=unit,
        start=offset,
        ambiguity=ambiguity,
    )


def deterministic(text: str):
    """Find bounded exact spans, choosing specific forms before simple numbers."""
    seen: list[tuple[int, int]] = []
    out = []
    for kind, expression in (
        ("currency", MONEY),
        ("date", DATE),
        ("time", TIME),
        ("percentage", PERCENT),
        ("measurement", MEASURE),
        ("statistic", STAT),
        ("number", NUMBER),
        ("quotation", QUOTE),
        ("acronym", ACRONYM),
    ):
        for found in re.finditer(
            expression, text, re.IGNORECASE if kind != "acronym" else 0
        ):
            a, b = found.span()
            if b - a > 250 or (
                kind not in ("quotation", "acronym")
                and any(a < end and start < b for start, end in seen)
            ):
                continue
            # Avoid auto-claiming substrings inside larger numeric literals.
            out.append(candidate_for(kind, found.group(), a))
            seen.append((a, b))
    return sorted(out, key=lambda c: c.start)[:40]
