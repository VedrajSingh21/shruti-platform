"""Immutable transcript revisions and real subtitle exports."""

import json

from fastapi import HTTPException

from ..audio_library.store import owned as owned_audio
from ..audio_library.store import verify_version
from ..db import digest, dumps, ident, now
from .contracts import MAX_CUES, MAX_TEXT
from .service import request_row


def owned(c, uid, tid):
    r = c.execute(
        "SELECT * FROM transcripts WHERE id=? AND owner=?", (tid, uid)
    ).fetchone()
    if not r:
        raise HTTPException(404, "Transcript not found.")
    return dict(r)


def revision(c, row, number=None):
    r = c.execute(
        "SELECT * FROM transcript_versions WHERE transcript=? AND version=?",
        (row["id"], number if number is not None else row["current_version"]),
    ).fetchone()
    if not r:
        raise HTTPException(404, "Transcript version not found.")
    payload = {k: r[k] for k in ("kind", "language", "title", "text")}
    payload["words"] = json.loads(r["words"])
    payload["metadata"] = json.loads(r["metadata"])
    payload["cues"] = [
        dict(p)
        for p in c.execute(
            "SELECT text,start_ms,end_ms,speaker,provenance FROM transcript_cues WHERE version_id=? ORDER BY ordinal",
            (r["id"],),
        )
    ]
    if digest(dumps(payload)) != r["checksum"]:
        raise HTTPException(409, "Transcript version integrity mismatch.")
    return {
        "id": r["id"],
        "version": r["version"],
        "parent_version": r["parent_version"],
        "created": r["created"],
        "checksum": r["checksum"],
        **payload,
    }


def detail(c, row, number=None):
    req = request_row(c, row["owner"], row["request"])
    return {
        "id": row["id"],
        "asset_id": req["source_asset"],
        "request_id": req["id"],
        "duration_ms": req["duration_ms"],
        "source_checksum": req["source_sha"],
        "configuration": json.loads(req["configuration"]),
        "current_version": row["current_version"],
        "revision": revision(c, row, number),
        "versions": [
            dict(r)
            for r in c.execute(
                "SELECT version,kind,checksum,created FROM transcript_versions WHERE transcript=? ORDER BY version DESC",
                (row["id"],),
            )
        ],
    }


def save_version(c, tid, number, parent, payload):
    if (
        len(payload["text"]) > MAX_TEXT
        or len(payload["cues"]) > MAX_CUES
        or len(dumps(payload).encode()) > 12 * 1024 * 1024
    ):
        raise HTTPException(413, "Transcript exceeds local version limits.")
    vid = ident()
    ts = now()
    sha = digest(dumps(payload))
    c.execute(
        "INSERT INTO transcript_versions VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            vid,
            tid,
            number,
            parent,
            payload["kind"],
            payload["language"],
            payload["title"],
            payload["text"],
            dumps(payload["words"]),
            dumps(payload["metadata"]),
            sha,
            ts,
        ),
    )
    for i, p in enumerate(payload["cues"]):
        c.execute(
            "INSERT INTO transcript_cues VALUES(?,?,?,?,?,?,?)",
            (
                vid,
                i,
                p["text"],
                p["start_ms"],
                p["end_ms"],
                p["speaker"],
                p["provenance"],
            ),
        )
    c.execute(
        "UPDATE transcripts SET current_version=?,updated=? WHERE id=?",
        (number, ts, tid),
    )
    return number


def check_cues(cues, duration, *, strict=False):
    end_prev = 0
    if strict and not cues:
        raise HTTPException(
            422,
            "No timed subtitle cues. Add manual timestamps before exporting subtitles.",
        )
    for p in cues:
        start, end = p["start_ms"], p["end_ms"]
        if (start is None) != (end is None):
            raise HTTPException(
                422, "Enter both start and end times, or leave both blank."
            )
        if start is None:
            if strict:
                raise HTTPException(
                    422,
                    "Some cues are untimed. Add actual manually reviewed timestamps before exporting subtitles.",
                )
            continue
        if not 0 <= start <= end <= duration:
            raise HTTPException(422, "Cue time is outside the source recording.")
        if strict and (end <= start or start < end_prev):
            raise HTTPException(
                422,
                "Subtitle cues must have positive duration and be in non-overlapping order. Adjust timestamps.",
            )
        end_prev = end


def edit(c, uid, tid, body):
    row = owned(c, uid, tid)
    current = revision(c, row)
    if body.expected_version != row["current_version"]:
        raise HTTPException(409, "Transcript version changed; reload before editing.")
    if row["current_version"] >= 500:
        raise HTTPException(409, "Transcript version limit reached.")
    req = request_row(c, uid, row["request"])
    if body.kind == "translated" and (
        not body.language or body.language == current["language"]
    ):
        raise HTTPException(
            422, "A translated version requires a different target language."
        )
    cues = []
    prior = {
        tuple(x[k] for k in ("text", "start_ms", "end_ms", "speaker")): x["provenance"]
        for x in current["cues"]
    }
    for p in body.cues:
        item = p.model_dump(mode="json")
        # If the exact cue is unchanged, retain the original timing source.
        # Otherwise explicitly identify user-edited timing/text, not provider output.
        matched = prior.get(
            tuple(item[k] for k in ("text", "start_ms", "end_ms", "speaker"))
        )
        cues.append({**item, "provenance": matched or "manual"})
    check_cues(cues, req["duration_ms"])
    payload = {
        "kind": body.kind,
        "language": body.language,
        "title": body.title,
        "text": body.text,
        "words": [],
        "metadata": {
            "provenance": "user_edited_translation"
            if body.kind == "translated"
            else "user_corrected",
            "original_provider_words_in_revision": 1,
        },
        "cues": cues,
    }
    save_version(c, tid, row["current_version"] + 1, row["current_version"], payload)
    return detail(c, owned(c, uid, tid))


def timestamp(ms, comma=False):
    hours, rem = divmod(ms, 3600000)
    minutes, rem = divmod(rem, 60000)
    seconds, milli = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{',' if comma else '.'}{milli:03d}"


def subtitle_text(text, fmt):
    # Plain cue text; no player markup, injection, or embedded cue separator.
    text = " ".join(
        "".join(c if c.isprintable() or c.isspace() else " " for c in text).split()
    ).replace("-->", "→")
    if fmt == "vtt":
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    else:
        text = text.replace("<", "‹").replace(">", "›")
    return text


def export(rev, duration, fmt):
    if fmt == "txt":
        return rev["text"] + "\n", "text/plain"
    if fmt == "json":
        return json.dumps(
            rev, ensure_ascii=False, indent=2, allow_nan=False
        ) + "\n", "application/json"
    check_cues(rev["cues"], duration, strict=True)
    blocks = []
    for i, cue in enumerate(rev["cues"], 1):
        label = (
            ("Speaker " + cue["speaker"] + ": ") if cue["speaker"] is not None else ""
        )
        text = subtitle_text(label + cue["text"], fmt)
        if not text:
            raise HTTPException(422, "Subtitle cue text is empty.")
        blocks.append(
            f"{i}\n{timestamp(cue['start_ms'], fmt == 'srt')} --> {timestamp(cue['end_ms'], fmt == 'srt')}\n{text}"
        )
    if fmt == "vtt":
        return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n", "text/vtt"
    return "\n\n".join(blocks) + "\n", "application/x-subrip"


def rendition(c, uid, tid, body):
    row = owned(c, uid, tid)
    if body.expected_version != row["current_version"]:
        raise HTTPException(409, "Transcript changed; reload first.")
    if row["current_version"] >= 500:
        raise HTTPException(409, "Transcript version limit reached.")
    source = revision(c, row, body.source_version)
    req = request_row(c, uid, row["request"])
    encoded, _ = export(source, req["duration_ms"], body.format)
    payload = {k: source[k] for k in ("language", "title", "text", "words", "cues")}
    payload["kind"] = "subtitle_rendition"
    payload["metadata"] = {
        "source_version": source["version"],
        "format": body.format,
        "rendition_sha256": digest(encoded),
    }
    save_version(c, tid, row["current_version"] + 1, source["version"], payload)
    return detail(c, owned(c, uid, tid))


def verified_source(c, uid, tid):
    row = owned(c, uid, tid)
    req = request_row(c, uid, row["request"])
    asset = owned_audio(c, uid, req["source_asset"], req["workspace"])
    verify_version(c, asset)
    if (
        asset["checksum"] != req["source_sha"]
        or asset["analysis_checksum"] != req["analysis_sha"]
    ):
        raise HTTPException(409, "Source audio integrity mismatch.")
    return row, req
