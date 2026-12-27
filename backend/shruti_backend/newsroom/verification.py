"""Conservative literal and numeric screens, not a fact-checker or translation model."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

_DIGITS = re.compile(r"(?<!\w)\d[\d,]*(?:\.\d+)?(?!\w)")
_SCALES = {
    "lakh": 100000,
    "lac": 100000,
    "लाख": 100000,
    "crore": 10000000,
    "करोड़": 10000000,
    "करोड": 10000000,
    "कोटी": 10000000,
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(
        "".join(
            str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text
        ).split()
    )


def decimal_value(text: str):
    """Recognize an unambiguous numeric literal, optionally with INR/count scale.

    Word-number readings and complex contextual meaning remain human-review work.
    """
    s = normalize(text)
    s = re.sub(r"^(?:₹\s*|inr\s+|rs\.?\s+)", "", s)
    s = re.sub(r"\s*(?:रुपये|रुपया|रुपयांची|rupees|rupee|inr)$", "", s)
    scale = 1
    for suffix, mult in _SCALES.items():
        if s.endswith(" " + suffix):
            s = s[: -(len(suffix) + 1)].strip()
            scale = mult
            break
    if not re.fullmatch(r"[0-9]{1,18}(?:,[0-9]{1,3})*(?:\.[0-9]{1,6})?", s):
        return None
    whole = s.split(".")[0]
    if "," in whole and not (
        re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+", whole)
        or re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{2})*,[0-9]{3}", whole)
    ):
        return None
    try:
        return Decimal(s.replace(",", "")) * scale
    except InvalidOperation:
        return None


def exact_span(text: str, excerpt: str):
    start = text.find(excerpt)
    if start < 0:
        return None
    if text.find(excerpt, start + 1) >= 0:
        return None
    end = start + len(excerpt)
    if (
        excerpt[0].isdecimal()
        and start
        and (
            text[start - 1].isdecimal()
            or (start >= 2 and text[start - 1] in ",." and text[start - 2].isdecimal())
        )
    ):
        return None
    if (
        excerpt[-1].isdecimal()
        and end < len(text)
        and (
            text[end].isdecimal()
            or (end + 1 < len(text) and text[end] in ",." and text[end + 1].isdecimal())
        )
    ):
        return None
    return [start, end]


def source_payload(title, segments, source_language):
    """Reject ambiguous claim anchors; preserve exact editor-supplied source bytes."""
    segment_keys, claim_keys = set(), set()
    result = []
    total = 0
    for segment in segments:
        if segment.key in segment_keys:
            raise ValueError("Source segment keys must be unique.")
        segment_keys.add(segment.key)
        total += len(segment.text)
        claims = []
        for claim in segment.claims:
            if claim.key in claim_keys:
                raise ValueError("Claim keys must be unique across the story.")
            claim_keys.add(claim.key)
            span = exact_span(segment.text, claim.excerpt)
            if span is None:
                raise ValueError(
                    f"Claim {claim.key} must identify one exact source excerpt."
                )
            if claim.kind in ("number", "currency"):
                expected = decimal_value(claim.value)
                if expected is None:
                    raise ValueError(
                        f"Claim {claim.key} needs an unambiguous canonical numeric value."
                    )
                seen = decimal_value(claim.excerpt)
                if seen is not None and expected != seen:
                    raise ValueError(
                        f"Source excerpt disagrees with canonical value for {claim.key}."
                    )
            claims.append({**claim.model_dump(), "source_span": span})
        result.append({"key": segment.key, "text": segment.text, "claims": claims})
    if total > 16000 or len(claim_keys) > 100:
        raise ValueError("Story exceeds the local source or claim limit.")
    return {
        "title": title,
        "source_language": source_language,
        "segments": result,
        "rights_confirmed": True,
    }


def script_screen(segment, text, bindings):
    claims = {x["key"]: x for x in segment["claims"]}
    if set(bindings) != set(claims):
        raise ValueError(
            "Bindings must cover exactly every source claim for this segment."
        )
    results = []
    spans = []
    for key, claim in claims.items():
        literal = bindings[key]
        span = exact_span(text, literal)
        status = "manual_semantic_review_required"
        if span is None:
            status = "missing_or_ambiguous_rendering"
        elif any(span[0] < end and start < span[1] for start, end in spans):
            status = "overlapping_rendering"
        else:
            spans.append(span)
            if claim["kind"] in ("number", "currency"):
                observed = decimal_value(literal)
                expected = decimal_value(claim["value"])
                if observed is not None:
                    status = (
                        "numeric_match" if observed == expected else "numeric_mismatch"
                    )
        results.append(
            {"claim_key": key, "rendering": literal, "span": span, "status": status}
        )
    blockers = {
        "missing_or_ambiguous_rendering",
        "overlapping_rendering",
        "numeric_mismatch",
    }
    return {
        "results": results,
        "blocking": any(r["status"] in blockers for r in results),
        "scope": "Literal/numeric screen only. Editor must confirm semantics, names, units, qualifications and translation fidelity.",
    }


def transcript_screen(script, transcript):
    normalized = normalize(transcript)
    results = []
    for key, literal in script["bindings"].items():
        needle = normalize(literal)
        # Numeric boundaries prevent 150 matching 1500. Other literals use exact
        # normalized substring; word forms and alternate readings need listening.
        expression = re.escape(needle)
        if needle and needle[0].isdigit():
            expression = r"(?<!\d)(?<!\d[,.])" + expression
        if needle and needle[-1].isdigit():
            expression += r"(?!\d|[,.]\d)"
        observed = bool(re.search(expression, normalized))
        results.append(
            {
                "claim_key": key,
                "expected_rendering": literal,
                "status": "literal_present" if observed else "suspected_discrepancy",
            }
        )
    return {
        "results": results,
        "status": "suspected_discrepancy"
        if any(x["status"] == "suspected_discrepancy" for x in results)
        else "literal_screen_pass"
        if results
        else "no_typed_claims",
        "scope": "Transcription screen, not an audio verdict. Unrecognized equivalent readings, ambiguous attribution or ASR errors require editorial listening.",
    }


def edition_transcript_screen(spoken_script, bindings, source_claims, transcript):
    """Screen exact narration context against pinned approved source claims.

    Reuse the contextual verifier, not a global search for matching digits.
    A screening result is never a listening verdict or release approval.
    """
    from ..speech_verification.normalization import ALGORITHM, screen

    results = []
    for key, rendering in bindings.items():
        claim = source_claims.get(key)
        if not claim:
            results.append({"claim_key": key, "expected_rendering": rendering,
                            "status": "ambiguous_source", "reason": "source_claim_missing"})
            continue
        observed = screen(spoken_script, {**claim, "binding": rendering}, transcript)
        results.append({**observed, "expected_rendering": rendering})
    statuses = {x["status"] for x in results}
    status = (
        "suspected_discrepancy" if "potential_discrepancy" in statuses
        else "transcription_uncertainty" if statuses - {"screening_passed"}
        else "screening_passed" if results else "no_typed_claims"
    )
    return {
        "results": results,
        "status": status,
        "algorithm": ALGORITHM,
        "scope": "Contextual transcript screen, not a speech or editorial verdict. "
                 "An independent listener must review pronunciation and full meaning.",
    }


def candidates(text):
    return [
        {"kind": "number_candidate", "excerpt": m.group(), "span": [m.start(), m.end()]}
        for m in _DIGITS.finditer(text)
    ][:50]
