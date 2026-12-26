"""Reviewable deterministic correction drafts for exact numeric source edits.

This is deliberately not a translation model. Non-numeric changes, ambiguous
text and changed context abstain and require a new editor-authored script.
"""

from __future__ import annotations

import json
import re
import unicodedata

from .contracts import ScriptInput
from .service import (
    access,
    active_variant,
    audit_checksum,
    create_script,
    fail,
    get_source,
    get_variant,
    script_approval,
    segment_digest,
    segments,
)
from .verification import decimal_value, exact_span, script_screen

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def patch_exact(text, replacements):
    edits = []
    for before, after in replacements:
        span = exact_span(text, before)
        if not span or any(
            span[0] < end and start < span[1] for start, end, _ in edits
        ):
            return None
        edits.append((span[0], span[1], after))
    for start, end, after in sorted(edits, reverse=True):
        text = text[:start] + after + text[end:]
    return text


def replace_numeric_literal(literal, old_value, new_value):
    """Preserve simple prefix/suffix and digit script; verify rewritten number."""
    expected, new = decimal_value(old_value), decimal_value(new_value)
    if expected is None or new is None or decimal_value(literal) != expected:
        return None
    matches = list(NUMBER.finditer(literal))
    if len(matches) != 1:
        return None
    match = matches[0]
    # Derive scale using 1 as a calibration literal. Never guess a scale.
    scale = decimal_value(literal[: match.start()] + "1" + literal[match.end() :])
    if scale is None or scale <= 0:
        return None
    scaled = new / scale
    canonical = format(scaled, "f")
    if "." in canonical:
        canonical = canonical.rstrip("0").rstrip(".")
    if not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,6})?", canonical):
        return None
    digits = [ch for ch in match.group() if ch.isdecimal()]
    bases = {ord(ch) - unicodedata.decimal(ch) for ch in digits}
    if len(bases) != 1:
        return None
    base = next(iter(bases))
    rendered = "".join(chr(base + int(ch)) if ch.isdigit() else ch for ch in canonical)
    candidate = literal[: match.start()] + rendered + literal[match.end() :]
    return candidate if decimal_value(candidate) == new else None


def numeric_source_patch(before, after):
    """Only support exact source changes fully explained by changed numeric claims."""
    if (
        before["payload"]["title"] != after["payload"]["title"]
        or before["payload"]["context_epoch"] != after["payload"]["context_epoch"]
    ):
        return None
    return True


def proposal_for(c, story, correction, language):
    sid = story["id"]
    if (
        correction["to_version"] != story["current_version"]
        or correction["change_kind"] != "changed"
    ):
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "Correction is historical, added or removed; draft from current approved source.",
        }
    old = get_source(c, sid, correction["from_version"])
    new = get_source(c, sid, correction["to_version"])
    if not new["approved"]:
        return {"language": language, "status": "source_review_required"}
    key = correction["segment_key"]
    prev = segments(old).get(key)
    current = segments(new).get(key)
    if not prev or not current or not numeric_source_patch(old, new):
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "Context changed; do not copy earlier narration automatically.",
        }
    old_claims = {v["key"]: v for v in prev["claims"]}
    new_claims = {v["key"]: v for v in current["claims"]}
    if set(old_claims) != set(new_claims):
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "Source claim set changed.",
        }
    edits = []
    for cid, a in old_claims.items():
        b = new_claims[cid]
        old_sem = {k: v for k, v in a.items() if k != "source_span"}
        new_sem = {k: v for k, v in b.items() if k != "source_span"}
        if old_sem == new_sem:
            continue
        if (
            a["kind"] not in ("number", "currency")
            or a["kind"] != b["kind"]
            or decimal_value(a["excerpt"]) != decimal_value(a["value"])
            or decimal_value(b["excerpt"]) != decimal_value(b["value"])
            or decimal_value(a["value"]) == decimal_value(b["value"])
        ):
            return {
                "language": language,
                "status": "manual_script_required",
                "reason": "A claim change is not an unambiguous numeric substitution.",
            }
        edits.append((a, b))
    if (
        not edits
        or patch_exact(prev["text"], [(a["excerpt"], b["excerpt"]) for a, b in edits])
        != current["text"]
    ):
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "Source text changed beyond exact numeric claim replacements.",
        }
    head = active_variant(c, sid, key, language)
    if not head:
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "No prior language script to reuse.",
        }
    head = get_variant(c, sid, head["id"])
    if head["source_segment_digest"] == segment_digest(new, current):
        return {
            "language": language,
            "status": "current_script_exists",
            "variant_id": head["id"],
        }
    if head["source_segment_digest"] != segment_digest(
        old, prev
    ) or not script_approval(c, head):
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "Prior script was not approved against the immediately affected source segment.",
        }
    old_script = json.loads(head["payload"])
    bindings = dict(old_script["bindings"])
    replacements = []
    for a, b in edits:
        literal = bindings[a["key"]]
        rewritten = replace_numeric_literal(literal, a["value"], b["value"])
        if rewritten is None:
            return {
                "language": language,
                "status": "manual_script_required",
                "reason": "Localized numeric rendering is ambiguous or uses words; editor must rewrite.",
            }
        replacements.append((literal, rewritten))
        bindings[a["key"]] = rewritten
    text = patch_exact(old_script["text"], replacements)
    if not text or script_screen(current, text, bindings)["blocking"]:
        return {
            "language": language,
            "status": "manual_script_required",
            "reason": "Proposed script failed literal/numeric screening.",
        }
    payload = ScriptInput(
        source_version=new["version"],
        segment_key=key,
        language=language,
        expected_previous_version=head["version"],
        text=text,
        bindings=bindings,
        delivery=old_script["requested_delivery"],
    ).model_dump()
    exact = {
        "story_id": sid,
        "correction_id": correction["id"],
        "source_checksum": new["checksum"],
        "prior_script_checksum": head["checksum"],
        "script": payload,
    }
    return {
        "language": language,
        "status": "draft_proposal",
        "proposal": exact,
        "approval_checksum": audit_checksum(exact),
        "scope": "Exact numeric substitution candidate only; not verified translation, audio generation or editorial approval.",
    }


def find_correction(c, sid, cid):
    r = c.execute(
        "SELECT * FROM news_corrections WHERE story=? AND id=?", (sid, cid)
    ).fetchone()
    if not r:
        fail(404, "Correction not found.")
    return r


def proposals(c, uid, sid, cid):
    story, _ = access(c, uid, sid)
    correction = find_correction(c, sid, cid)
    return {
        "correction_id": cid,
        "items": [
            proposal_for(c, story, correction, lang)
            for lang in json.loads(story["target_languages"])
        ],
        "provider_calls": 0,
    }


def apply(c, uid, sid, cid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    if body.language not in json.loads(story["target_languages"]):
        fail(422, "Language not configured for this story.")
    correction = find_correction(c, sid, cid)
    result = proposal_for(c, story, correction, body.language)
    if (
        result["status"] != "draft_proposal"
        or result["approval_checksum"] != body.approval_checksum
    ):
        fail(
            409,
            "Correction proposal changed or requires manual revision. Refresh and review.",
        )
    return create_script(
        c, uid, sid, ScriptInput.model_validate(result["proposal"]["script"])
    )
