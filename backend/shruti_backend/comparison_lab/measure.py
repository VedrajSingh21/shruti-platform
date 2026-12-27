"""Descriptive acoustic, lexical and entity comparison strictly bound to recorded evidence."""

from __future__ import annotations

import difflib
import re
from decimal import Decimal, InvalidOperation

from ..newsroom.verification import normalize
from ..speech_verification.normalization import (
    CURRENCIES,
    MONTHS,
    SMALL,
    canonical,
    lex,
    serial,
)

ALGORITHM = "voice-comparison-v2"
METRICS = {
    "duration_ms": "ms",
    "sample_rate": "Hz",
    "channels": "channels",
    "speaking_rate_wpm": "words/min",
    "peak_dbfs": "dBFS",
    "rms_dbfs": "dBFS",
    "integrated_lufs": "LUFS",
    "loudness_range_lu": "LU",
    "true_peak_dbtp": "dBTP",
    "pitch_median_hz": "Hz",
    "pitch_p10_hz": "Hz",
    "pitch_min_hz": "Hz",
    "pitch_max_hz": "Hz",
    "pitch_p90_hz": "Hz",
    "pause_count": "regions",
    "pause_duration_ms": "ms",
    "mean_pause_duration_ms": "ms",
    "breath_candidate_count": "regions",
    "breath_candidate_duration_ms": "ms",
    "mean_breath_candidate_duration_ms": "ms",
    "pause_fraction": "fraction",
    "breath_candidate_count_per_minute": "regions/min",
    "pitch_sd_hz": "Hz",
    "voiced_pitch_fraction": "fraction",
    **{f"{prefix}_{quantile}_{unit}": ("dBFS" if unit=="dbfs" else unit) for prefix, unit in (
        ("pause_duration", "ms"), ("breath_candidate_duration", "ms"),
        ("breath_candidate_spacing", "ms"), ("breath_candidate_rms", "dbfs")
    ) for quantile in ("p10","median","p90","sd")},
    "clipping_sample_count": "samples",
    "clipping_fraction": "fraction",
    "spectral_centroid_hz": "Hz",
    "energy_median_dbfs": "dBFS",
    "energy_p10_dbfs": "dBFS",
    "energy_p90_dbfs": "dBFS",
}

# Bounded transcript comparisons: no invented alignment, no inference of truth.
TOKEN_LIMIT = 1200
CANDIDATE_LIMIT = 100
NUM = r"[+\-−]?\d+(?:,\d+)*(?:\.\d+)?"
ENTITY = re.compile(
    rf"(?<!\w)(?:(?:₹\s*|\b(?:INR|Rs\.?)\s+){NUM}(?:\s+(?:lakh|lac|crore|लाख|करोड़|करोड|कोटी))?|"
    rf"{NUM}(?:\s+(?:lakh|lac|crore|लाख|करोड़|करोड|कोटी))?\s*(?:rupees?\b|रुपये|रुपया|रुपयांची)|"
    rf"{NUM}\s*(?:%|percent\b|per cent\b|प्रतिशत|टक्के)|"
    r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|"
    r"\d{1,2}:\d{2}(?:\s*[AP]M)?|"
    rf"{NUM}\s*(?:km/h|km|kg|mg|cm|mm|kWh|MW|GW|litres?|metres?|meters?|किमी|मीटर)(?!\w)|"
    r"0\d+|[A-Z]{2,8}(?!\w)|"
    rf"{NUM}(?:\s+(?:lakh|lac|crore|लाख|करोड़|करोड|कोटी))?)(?!\w)"
)


def words(text):
    return [v for v, _, _ in lex(text) if any(ch.isalnum() for ch in v)]


def finite(value):
    import math

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def deltas(left, right):
    out = {}
    for name, unit in METRICS.items():
        a, b = left.get(name), right.get(name)
        out[name] = {
            "a": a,
            "b": b,
            "delta": round(b - a, 6) if finite(a) and finite(b) else None,
            "unit": unit,
        }
    return out


def band_deltas(left, right):
    a = left.get("frequency_bands") or {}
    b = right.get("frequency_bands") or {}
    return {
        k: {
            "a": a.get(k),
            "b": b.get(k),
            "delta": round(b[k] - a[k], 6)
            if finite(a.get(k)) and finite(b.get(k))
            else None,
            "unit": "power fraction",
        }
        for k in sorted(set(a) | set(b))
    }


def entity_value(text):
    normalized = normalize(text)
    # Leading-zero forms are identifier-like and never coerced to integers.
    if re.fullmatch(r"0\d+", normalized):
        kind = "identifier"
    elif re.search(r"[/.-]\d+[/.-]\d+$", normalized):
        kind = "date"
    elif ":" in normalized:
        kind = "time"
    elif re.fullmatch(r"[A-Z]{2,8}", text) and not re.fullmatch(
        r"INR|USD|EUR|GBP", text
    ):
        kind = "acronym"
    elif re.search(r"%|percent|per cent|प्रतिशत|टक्के", normalized):
        kind = "percentage"
    elif re.search(r"₹|\binr\b|\brs\.?\s|rupees?|रुपये|रुपया|\$|\busd\b|€|£", normalized):
        kind = "currency"
    elif re.search(
        r"(km/h|km|kg|mg|cm|mm|kwh|mw|gw|litres?|metres?|meters?|किमी|मीटर)$",
        normalized,
    ):
        kind = "measurement"
    else:
        kind = "number"
    value, unit = canonical(text, kind)
    return kind, serial(value) if value is not None else None, unit


def entities(text):
    # Numeric literal candidates plus bounded actual spoken-word groups using
    # Task08's deterministic number/units/date/time decoder. No language
    # inference or hallucinated entity extraction.
    candidate_spans = [(m.start(), m.end()) for m in ENTITY.finditer(text)][
        : CANDIDATE_LIMIT * 4
    ]
    lexed = lex(text)
    word_limited = len(lexed) > TOKEN_LIMIT
    lexed = lexed[:TOKEN_LIMIT]
    for i, (token, start, _) in enumerate(lexed):
        if (
            token not in SMALL
            and token not in MONTHS
            and token not in CURRENCIES
            and not re.match(r"^[+-]?\d", token)
        ):
            continue
        # Prefer a longest unambiguous typed phrase. A number may end in
        # currency/measurement, month/year, or a time marker.
        best = None
        for j in range(i, min(len(lexed), i + 8)):
            end = lexed[j][2]
            phrase = text[start:end]
            for k in (
                "currency",
                "percentage",
                "measurement",
                "date",
                "time",
                "number",
            ):
                v, u = canonical(phrase, k)
                if v is not None:
                    best = (start, end, k, serial(v), u)
                    break
        if best:
            candidate_spans.append((best[0], best[1]))
    # Prefer longest non-overlapping spans at a shared start. A typed
    # candidate may absorb a numeric substring but never silently merge
    # arbitrary separate values.
    typed = []
    for start, end in sorted(
        set(candidate_spans), key=lambda x: (x[0], -(x[1] - x[0]))
    ):
        if typed and start < typed[-1][1]:
            continue
        typed.append((start, end))
    result = []
    for i, (start, end) in enumerate(typed[:CANDIDATE_LIMIT]):
        prev = typed[i - 1][1] if i else 0
        after = typed[i + 1][0] if i + 1 < len(typed) else len(text)
        before = words(text[prev:start])[-3:]
        following = words(text[end:after])[:3]
        literal = text[start:end]
        kind, value, unit = entity_value(literal)
        if value is None and kind == "number":
            for k in ("currency", "percentage", "measurement", "date", "time"):
                v, u = canonical(literal, k)
                if v is not None:
                    kind, value, unit = k, serial(v), u
                    break
        # Contextual identifier hints establish a literal string role only;
        # without those hints ambiguous leading-zero forms stay identifier-like.
        if before and before[-1] in {
            "code",
            "identifier",
            "id",
            "pin",
            "reference",
            "account",
            "कोड",
            "आईडी",
        }:
            v, u = canonical(literal, "identifier")
            if v is not None:
                kind, value, unit = "identifier", serial(v), u
        result.append(
            {
                "kind": kind,
                "literal": literal,
                "normalized": value,
                "unit": unit,
                "span": [start, end],
                "left_context": before,
                "right_context": following,
            }
        )
    return result, word_limited or len(typed) > CANDIDATE_LIMIT


def equal_value(a, b):
    if a["unit"] != b["unit"]:
        return False
    if a["kind"] in ("number", "currency", "percentage", "measurement"):
        try:
            return Decimal(a["normalized"]) == Decimal(b["normalized"])
        except (InvalidOperation, TypeError):
            return False
    return a["normalized"] == b["normalized"]


def entity_differences(a, b, comparable):
    lhs, cut_a = entities(a)
    rhs, cut_b = entities(b)
    # An exact, unique bilateral role/context match is required. Repeated
    # values in different places cannot turn a candidate discrepancy into pass.
    pairs = []
    used = set()
    for i, left in enumerate(lhs):
        key = (left["kind"], left["left_context"], left["right_context"])
        context = left["left_context"] + left["right_context"]
        same_left = [
            x for x in lhs if (x["kind"], x["left_context"], x["right_context"]) == key
        ]
        same_right = [
            j
            for j, x in enumerate(rhs)
            if (x["kind"], x["left_context"], x["right_context"]) == key
        ]
        match = (
            same_right[0]
            if comparable
            and len(context) >= 2
            and len(same_left) == len(same_right) == 1
            and same_right[0] not in used
            else None
        )
        if match is None:
            pairs.append({"a": left, "b": None, "status": "uncertain_context"})
        else:
            used.add(match)
            right = rhs[match]
            status = (
                "uncertain_value"
                if left["normalized"] is None or right["normalized"] is None
                else "same_normalized_value"
                if equal_value(left, right)
                else "candidate_difference"
            )
            pairs.append({"a": left, "b": right, "status": status})
    pairs.extend(
        {"a": None, "b": x, "status": "uncertain_context"}
        for j, x in enumerate(rhs)
        if j not in used
    )
    return {
        "items": pairs,
        "truncated": cut_a or cut_b,
        "scope": "Literal transcript candidates only; no independent verification of meaning or speech error. Names and unrecognized spoken forms require human review.",
    }


def timed_words(tr):
    if not tr:
        return None
    # Actual returned word boundaries only; never infer timings from duration.
    # A corrected/translated transcript may have changed text without matching
    # word timestamps: require exact normalized token coverage below.
    ws = tr.get("words") or []
    if not ws or len(ws) > TOKEN_LIMIT:
        return None
    out = []
    prior = -1
    for w in ws:
        s, e = w.get("start_ms"), w.get("end_ms")
        value = w.get("text", w.get("word", ""))
        if (
            not isinstance(value, str)
            or not isinstance(s, int)
            or not isinstance(e, int)
            or not 0 <= s < e <= tr["duration_ms"]
            or s < prior
        ):
            return None
        token = words(value)
        if len(token) != 1:
            return None
        prior = e
        out.append({"token": token[0], "text": value, "start_ms": s, "end_ms": e})
    if [w["token"] for w in out] != words(tr["text"]):
        return None
    return out


def compare_transcripts(a, b, *, same_text_confirmed=False):
    if not a or not b:
        return {
            "status": "unavailable",
            "alignment": [],
            "diff": [],
            "entities": {"items": [], "truncated": False},
            "scope": "Select exact stored transcripts to compare text.",
        }
    comparable = bool(
        a["language"]
        and a["language"] == b["language"]
        and a["language"] not in ("unknown", "und")
    )
    aw, bw = words(a["text"]), words(b["text"])
    if not comparable:
        # Cross-language literal inventories are shown separately. Neither
        # sequence nor acoustic units are aligned one-to-one.
        entities_result = entity_differences(a["text"], b["text"], False)
        return {
            "status": "different_or_unknown_language",
            "alignment": [],
            "diff": [],
            "entities": entities_result,
            "scope": "Cross-language/unknown language transcript inventories only; no lexical or acoustic alignment.",
        }
    truncated = max(len(aw), len(bw)) > TOKEN_LIMIT
    diff = []
    if not truncated:
        for op, i, j, k, l in difflib.SequenceMatcher(
            None, aw, bw, autojunk=False
        ).get_opcodes():
            if op != "equal":
                diff.append(
                    {
                        "operation": op,
                        "a": " ".join(aw[i:j]),
                        "b": " ".join(bw[k:l]),
                        "a_tokens": [i, j],
                        "b_tokens": [k, l],
                    }
                )
    valid_a, valid_b = timed_words(a), timed_words(b)
    alignment = []
    if same_text_confirmed and not truncated and aw == bw and valid_a and valid_b:
        alignment = [
            {
                "token": x["text"],
                "a_ms": [x["start_ms"], x["end_ms"]],
                "b_ms": [y["start_ms"], y["end_ms"]],
            }
            for x, y in zip(valid_a, valid_b)
        ]
    return {
        "status": "same_language",
        "truncated": truncated or len(diff) > 100,
        "diff": diff[:100],
        "entities": entity_differences(
            a["text"], b["text"], same_text_confirmed and comparable
        ),
        "alignment": alignment,
        "scope": "Equal normalized full transcripts with complete actual word timestamps and explicit same-script confirmation are required for timing alignment. ASR differences are not speech errors.",
    }
