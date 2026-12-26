"""Versioned scripts, exact request plans and persistent generation manifests."""

import json
import re

from fastapi import HTTPException

from ..db import digest, dumps, ident, now
from ..foundation.assets import workspace
from ..foundation.capabilities import registry
from ..foundation.contracts import TTS, Submit, validate_operation
from ..foundation.jobs import enqueue, private_values
from ..foundation.jobs import view as job_view
from .contracts import MAX_REQUESTS, MAX_SCRIPT_CHARS, Draft


def owned_script(c, uid, sid):
    row = c.execute(
        "SELECT * FROM studio_scripts WHERE id=? AND owner=?", (sid, uid)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Script not found.")
    return dict(row)


def version(c, script, number=None):
    row = c.execute(
        "SELECT * FROM studio_versions WHERE script=? AND version=?",
        (script["id"], number if number is not None else script["current_version"]),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Script revision not found.")
    # Explicitly reconstruct the exact editable draft to verify its checksum.
    data = {
        "title": row["title"],
        "model": row["model_alias"],
        "sample_rate": row["sample_rate"],
        "glossary": json.loads(row["glossary"]),
        "segments": [
            {"text": r["text"], **json.loads(r["settings"])}
            for r in c.execute(
                "SELECT * FROM studio_segments WHERE revision=? ORDER BY position",
                (row["id"],),
            )
        ],
    }
    if digest(dumps(data)) != row["checksum"]:
        raise HTTPException(409, "Script revision integrity check failed.")
    return {
        **data,
        "id": row["id"],
        "version": row["version"],
        "checksum": row["checksum"],
        "created": row["created"],
    }


def script_view(c, row, number=None):
    return {
        **row,
        "revision": version(c, row, number),
        "versions": [
            dict(r)
            for r in c.execute(
                "SELECT version,checksum,created FROM studio_versions WHERE script=? ORDER BY version DESC",
                (row["id"],),
            )
        ],
    }


def replace_terms(text, glossary):
    # One pass, longest match first, so replacements never cascade. Literal,
    # case-sensitive whole terms; scripts themselves remain unchanged.
    if not glossary:
        return text
    terms = {g["term"]: g["spoken"] for g in glossary}
    pattern = (
        r"(?<!\w)(?:"
        + "|".join(re.escape(t) for t in sorted(terms, key=lambda k: (-len(k), k)))
        + r")(?!\w)"
    )
    return re.sub(pattern, lambda m: terms[m.group(0)], text)


def split_text(text, limit):
    # Prefer existing whitespace. Never omit non-whitespace characters or
    # silently truncate. A single overlong token must be edited by its author.
    parts = []
    rest = text.strip()
    while len(rest) > limit:
        cuts = [m.start() for m in re.finditer(r"\s+", rest[: limit + 1]) if m.start()]
        if not cuts:
            raise HTTPException(
                422,
                "A word exceeds the model length limit; insert a suitable word boundary.",
            )
        cut = cuts[-1]
        parts.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        parts.append(rest)
    return parts


def verify_draft(settings, draft):
    data = Draft.model_validate(draft).model_dump(mode="json")
    if sum(len(s["text"]) for s in data["segments"]) > MAX_SCRIPT_CHARS:
        raise HTTPException(422, "Script exceeds the 30,000-character limit.")
    if len({g["term"] for g in data["glossary"]}) != len(data["glossary"]):
        raise HTTPException(422, "Glossary terms must be unique.")
    if any(v in dumps(data) for v in private_values(settings)):
        raise HTTPException(422, "Script contains private server configuration.")
    # Check supported settings independently of text size; plan applies the
    # actual length limit after explicit glossary replacement.
    for s in data["segments"]:
        try:
            validate_operation(
                settings,
                TTS(
                    operation="speech_generation",
                    model=data["model"],
                    sample_rate=data["sample_rate"],
                    **{**s, "text": "a"},
                ),
            )
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
    return data


def save(c, settings, uid, body, sid=None):
    data = verify_draft(
        settings, body.model_dump(exclude={"workspace_id", "expected_version"})
    )
    checksum = digest(dumps(data))
    ts = now()
    if sid:
        script = owned_script(c, uid, sid)
        current = version(c, script)
        if body.expected_version != script["current_version"]:
            raise HTTPException(
                409, "Script was edited elsewhere; reload before saving."
            )
        if current["checksum"] == checksum:
            return script_view(c, script)
        number = current["version"] + 1
        if number > 500:
            raise HTTPException(409, "Revision limit reached; create a new script.")
        c.execute(
            "UPDATE studio_scripts SET current_version=?,updated=? WHERE id=?",
            (number, ts, sid),
        )
    else:
        workspace(c, uid, body.workspace_id)
        if (
            c.execute(
                "SELECT count(*) FROM studio_scripts WHERE owner=?", (uid,)
            ).fetchone()[0]
            >= 200
        ):
            raise HTTPException(409, "Script limit reached.")
        sid, number = ident(), 1
        c.execute(
            "INSERT INTO studio_scripts VALUES(?,?,?,?,?,?)",
            (sid, body.workspace_id, uid, number, ts, ts),
        )
    revision = ident()
    c.execute(
        "INSERT INTO studio_versions VALUES(?,?,?,?,?,?,?,?,?)",
        (
            revision,
            sid,
            number,
            data["title"],
            data["model"],
            data["sample_rate"],
            dumps(data["glossary"]),
            checksum,
            ts,
        ),
    )
    for i, segment in enumerate(data["segments"]):
        c.execute(
            "INSERT INTO studio_segments VALUES(?,?,?,?)",
            (
                revision,
                i,
                segment["text"],
                dumps({k: v for k, v in segment.items() if k != "text"}),
            ),
        )
    return script_view(c, owned_script(c, uid, sid))


def plan(settings, rev, positions=None, voice=None):
    selected = (
        sorted(set(positions))
        if positions is not None
        else list(range(len(rev["segments"])))
    )
    if not selected or selected[-1] >= len(rev["segments"]):
        raise HTTPException(422, "Selected paragraph does not exist in this revision.")
    cap = registry(settings)["speech_generation"]["models"].get(rev["model"])
    if not cap:
        raise HTTPException(422, "Model is no longer configured.")
    result = []
    for position in selected:
        s = rev["segments"][position]
        text = replace_terms(s["text"], rev["glossary"])
        if cap.get("text_emotion_tags"):
            tags = re.findall(r"<(/?[A-Za-z]+)>", text)
            sound_tags = re.findall(r"\[([A-Z]+)\]", text)
            if any(t.lstrip("/") not in cap["text_emotion_tags"] for t in tags) or any(
                t not in cap["text_sound_tags"] for t in sound_tags
            ):
                raise HTTPException(
                    422,
                    "Use only the configured model's supported emotion and sound tags.",
                )
            if (tags or sound_tags) and len(text) > cap["max_characters"]:
                raise HTTPException(
                    422,
                    "Split tagged narration into shorter paragraphs manually to preserve its delivery.",
                )
        for part, chunk in enumerate(split_text(text, cap["max_characters"])):
            try:
                op = TTS(
                    operation="speech_generation",
                    model=rev["model"],
                    sample_rate=rev["sample_rate"],
                    **{**s, "text": chunk, "voice": voice or s["voice"]},
                )
                validate_operation(settings, op)
            except ValueError as e:
                raise HTTPException(422, str(e)) from None
            result.append(
                {
                    "position": position,
                    "part": part,
                    "input": op.model_dump(mode="json"),
                }
            )
            if len(result) > MAX_REQUESTS:
                raise HTTPException(
                    422,
                    "Select fewer paragraphs: at most 20 provider requests per batch.",
                )
    return result


def owned_generation(c, uid, gid):
    row = c.execute(
        "SELECT * FROM studio_generations WHERE owner=? AND id=?", (uid, gid)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Generation not found.")
    return dict(row)


def generation_segments(c, gid):
    return [
        dict(r)
        for r in c.execute(
            "SELECT * FROM studio_generation_segments WHERE generation=? ORDER BY ordinal",
            (gid,),
        )
    ]


def checked_parts(c, row):
    """Validate exact manifest and shared-job fingerprint before local reuse."""
    manifest = json.loads(row["manifest"])
    parts = generation_segments(c, row["id"])
    if (
        digest(dumps(manifest)) != row["fingerprint"]
        or manifest["revision"] != row["revision"]
        or manifest["parent"] != row["parent"]
        or len(manifest["entries"]) != len(parts)
    ):
        raise HTTPException(409, "Generation manifest integrity mismatch.")
    for i, (p, entry) in enumerate(zip(parts, manifest["entries"])):
        if (
            p["ordinal"] != i
            or p["position"] != entry["position"]
            or p["part"] != entry["part"]
            or json.loads(p["input"]) != entry["input"]
        ):
            raise HTTPException(409, "Generation paragraph integrity mismatch.")
        job = c.execute(
            "SELECT fingerprint,output_ref,status FROM shared_jobs WHERE id=? AND owner=? AND workspace=? AND operation='speech_generation'",
            (p["job"], row["owner"], row["workspace"]),
        ).fetchone()
        if not job or job["fingerprint"] != digest(dumps(entry["input"])):
            raise HTTPException(409, "Generation job input mismatch.")
        if p["audio_asset"]:
            asset = c.execute(
                "SELECT source_ref,source_type,checksum FROM library_audio WHERE id=? AND workspace=? AND owner=?",
                (p["audio_asset"], row["workspace"], row["owner"]),
            ).fetchone()
            source = c.execute(
                "SELECT checksum FROM shared_assets WHERE id=? AND workspace=? AND owner=?",
                (job["output_ref"], row["workspace"], row["owner"]),
            ).fetchone()
            if (
                not asset
                or not source
                or job["status"] != "completed"
                or asset["source_type"] != "provider_generated"
                or asset["source_ref"] != job["output_ref"]
                or asset["checksum"] != source["checksum"]
            ):
                raise HTTPException(409, "Generation audio provenance mismatch.")
    return parts


def generation_view(c, row):
    parts = []
    for p in checked_parts(c, row):
        j = c.execute(
            "SELECT * FROM shared_jobs WHERE id=? AND owner=? AND workspace=?",
            (p["job"], row["owner"], row["workspace"]),
        ).fetchone()
        parts.append(
            {
                "ordinal": p["ordinal"],
                "position": p["position"],
                "part": p["part"],
                "input": json.loads(p["input"]),
                "job": job_view(dict(j)),
                "audio_asset": p["audio_asset"],
                "storage_error": p["storage_error"],
            }
        )
    done = sum(bool(p["audio_asset"]) for p in parts)
    errors = sum(
        p["job"]["status"] in ("failed", "cancelled") or bool(p["storage_error"])
        for p in parts
    )
    active = any(
        p["job"]["status"] in ("queued", "running", "cancellation_requested")
        or (
            p["job"]["status"] == "completed"
            and not p["audio_asset"]
            and not p["storage_error"]
        )
        for p in parts
    )
    status = (
        "completed"
        if row["assembled_asset"] and done == len(parts)
        else (
            "processing"
            if active or (done == len(parts) and not row["assembly_error"])
            else ("partial_failure" if done else "failed")
        )
    )
    return {
        "id": row["id"],
        "script_id": row["script"],
        "revision_id": row["revision"],
        "workspace_id": row["workspace"],
        "parent": row["parent"],
        "created": row["created"],
        "assembled_asset": row["assembled_asset"],
        "assembly_error": row["assembly_error"],
        "status": status,
        "completed_parts": done,
        "failed_parts": errors,
        "parts": parts,
    }


def create_generation(
    c, settings, user, script, rev, key, entries, *, parent=None, reuse=None
):
    uid, wid = user["id"], script["workspace"]
    reuse = reuse or {}
    manifest = {
        "revision": rev["id"],
        "parent": parent,
        "entries": entries,
        "reuse": sorted(reuse),
    }
    fingerprint = digest(dumps(manifest))
    old = c.execute(
        "SELECT * FROM studio_generations WHERE owner=? AND workspace=? AND idempotency_key=?",
        (uid, wid, key),
    ).fetchone()
    if old:
        if old["fingerprint"] != fingerprint:
            raise HTTPException(409, "Generation key used for different inputs.")
        return generation_view(c, dict(old))
    if (
        c.execute(
            "SELECT count(*) FROM studio_generations WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= 500
    ):
        raise HTTPException(409, "Generation history limit reached.")
    gid = ident()
    c.execute(
        "INSERT INTO studio_generations(id,workspace,owner,script,revision,idempotency_key,fingerprint,parent,manifest,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            gid,
            wid,
            uid,
            script["id"],
            rev["id"],
            key,
            fingerprint,
            parent,
            dumps(manifest),
            now(),
        ),
    )
    for ordinal, part in enumerate(entries):
        if ordinal in reuse:
            prior = reuse[ordinal]
            jid, audio_asset = prior["job"], prior["audio_asset"]
        else:
            body = Submit(
                workspace_id=wid,
                idempotency_key="studio:" + gid + ":" + str(ordinal),
                input=part["input"],
                permits_provider_processing=True,
                confirms_free_credits_and_no_billing=True,
            )
            job = enqueue(c, settings, user, body, active_limit=MAX_REQUESTS)
            jid, audio_asset = job["id"], None
        c.execute(
            "INSERT INTO studio_generation_segments(generation,workspace,owner,ordinal,position,part,job,input,audio_asset) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                gid,
                wid,
                uid,
                ordinal,
                part["position"],
                part["part"],
                jid,
                dumps(part["input"]),
                audio_asset,
            ),
        )
    return generation_view(c, owned_generation(c, uid, gid))
