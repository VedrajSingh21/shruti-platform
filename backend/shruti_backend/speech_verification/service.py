"""Version-pinned verification of actual generated recordings; no invented evidence."""

from __future__ import annotations

import json
import secrets
import time

from fastapi import HTTPException

from ..audio_library import store as audio
from ..config import foundation_ready
from ..db import digest, dumps, ident, now
from ..foundation.jobs import reserved_calls
from ..newsroom import service as newsroom
from ..studio import service as studio
from ..studio.contracts import Create as StudioCreate
from ..transcription import service as asr
from ..transcription import versions as tx
from ..transcription.contracts import Plan as AsrPlan
from ..transcription.contracts import Submit as AsrSubmit
from ..transcription.materialize import combine
from .normalization import ALGORITHM, canonical, lex, screen


def fail(code, detail):
    raise HTTPException(code, detail)


def check_json(payload, checksum):
    value = json.loads(payload)
    if digest(dumps(value)) != checksum:
        fail(409, "Verification evidence checksum mismatch.")
    return value


def text_equal(a, b):
    return " ".join(a.split()) == " ".join(b.split())


def generated(c, uid, gid, aid):
    g = studio.owned_generation(c, uid, gid)
    s = studio.owned_script(c, uid, g["script"])
    v = c.execute(
        "SELECT version FROM studio_versions WHERE id=? AND script=?",
        (g["revision"], s["id"]),
    ).fetchone()
    rev = studio.version(c, s, v[0]) if v else None
    if rev is None:
        fail(409, "Generated script revision unavailable.")
    p = studio.generation_view(c, g)["parts"]
    a = audio.owned(c, uid, aid, g["workspace"])
    audio.verify_version(c, a)
    original = a
    edit_history = []
    if a["source_type"] == "processed":
        from ..audio_refinement.service import history

        ops = {item["id"]: item for item in history(c, uid, aid)["operations"]}
        for _ in range(50):
            if original["source_type"] != "processed":
                break
            op = ops.get(original["source_ref"])
            if (
                not op
                or not original["parent"]
                or not op["inputs"]
                or op["inputs"][0]["asset"] != original["parent"]
                or not any(
                    x["asset"] == original["id"]
                    and x["checksum"] == original["checksum"]
                    for x in op["outputs"]
                )
            ):
                fail(
                    409,
                    "Processed recording lacks a verified refinement-operation parent pin.",
                )
            for entry in op["inputs"]:
                parent = audio.owned(c, uid, entry["asset"], g["workspace"])
                audio.verify_version(c, parent)
                if parent["checksum"] != entry["checksum"]:
                    fail(409, "Edited input checksum changed.")
            edit_history.append(op)
            original = audio.owned(c, uid, original["parent"], g["workspace"])
            if original["lineage"] != a["lineage"]:
                fail(409, "Edited lineage changed.")
        else:
            fail(422, "Edited lineage is too deep.")
        audio.verify_version(c, original)
    source_aid = original["id"]
    if g["assembled_asset"] == source_aid and p and all(x["audio_asset"] for x in p):
        selected = p
    else:
        selected = [x for x in p if x["audio_asset"] == source_aid]
        if len(selected) != 1:
            fail(
                409, "Select an exact completed Studio generation recording or segment."
            )
    if original["source_type"] != "provider_generated":
        fail(409, "Audio must have validated provider generation provenance.")
    if len(selected) > 1 and (
        original["source_ref"] != gid or g["assembled_asset"] != source_aid
    ):
        fail(409, "Assembled audio provenance does not match the generation.")
    if len(selected) == 1 and selected[0]["audio_asset"] != source_aid:
        fail(409, "Generation audio provenance changed.")
    if any(x["job"]["status"] != "completed" for x in selected):
        fail(409, "Generation has not completed.")
    text = " ".join(x["input"]["text"] for x in selected)
    langs = {x["input"]["language"] for x in selected}
    if len(langs) != 1 or len(text) > 2500:
        fail(
            422,
            "Verify one narration segment (up to 2,500 characters, one configured language) at a time.",
        )
    return (
        g,
        s,
        rev,
        a,
        selected,
        text,
        next(iter(langs)),
        {
            "kind": "processed_derivative" if edit_history else "provider_generated",
            "original_generated_asset": source_aid,
            "original_generated_checksum": original["checksum"],
            "edits": edit_history,
        },
    )


def source_claims(c, user, sid, vid, text, language, *, correction=None):
    story, _ = newsroom.access(c, user["id"], sid, {"owner", "editor"})
    var = newsroom.get_variant(c, sid, vid)
    source, seg = newsroom.current_source_for_variant(c, story, var)
    if not newsroom.script_approval(c, var):
        fail(409, "Approve exact newsroom script before verification.")
    vp = json.loads(var["payload"])
    if var["language"] != language or not text_equal(
        vp["text"] if correction is None else correction["text"], text
    ):
        fail(
            409,
            "Selected generated text/language does not match the approved newsroom narration or applied correction.",
        )
    bindings = vp["bindings"] if correction is None else correction["bindings"]
    claims = []
    for item in seg["claims"]:
        claim = {
            k: v for k, v in item.items() if k in {"key", "kind", "value", "excerpt"}
        }
        claim["binding"] = bindings[item["key"]]
        # Reuse reviewed richer Task 06 typed evidence if it uniquely applies.
        records = c.execute(
            """SELECT r.payload,r.checksum FROM news_intel_applications a
           JOIN news_intel_reviews r ON r.claim=a.claim AND r.version=a.review_version
           WHERE a.story=? AND a.source_version=? AND a.applied_key=?""",
            (sid, source["version"], item["key"]),
        ).fetchall()
        if len(records) == 1:
            p = check_json(records[0]["payload"], records[0]["checksum"]).get(
                "effective", {}
            )
            if p.get("kind") in {
                "percentage",
                "measurement",
                "statistic",
                "acronym",
                "technical_term",
            }:
                claim["kind"] = p["kind"]
                claim["value"] = p.get("normalized") or item["value"]
            if p.get("unit"):
                claim["unit"] = p["unit"]
        # Explicit identifier kind doesn't exist in the original newsroom schema.
        # Only a clear leading-zero literal in an 'other' claim is interpreted as ID.
        if (
            claim["kind"] == "other"
            and len(claim["value"]) > 1
            and claim["value"].startswith("0")
            and claim["value"].isdigit()
        ):
            claim["kind"] = "identifier"
        claims.append(claim)
    return source, var, claims


def transcript(c, uid, tid, aid):
    row, req = tx.verified_source(c, uid, tid)
    v = tx.revision(c, row, 1)
    if (
        req["source_asset"] != aid
        or v["kind"] != "provider_original"
        or json.loads(req["configuration"])["mode"]
        not in {"verbatim", "transcribe", "codemix"}
    ):
        fail(
            409,
            "Select the original unmodified Saaras transcription of this exact generated recording.",
        )
    # Revalidate actual immutable raw provider outputs, not edited transcripts or fixtures.
    original = combine(c, req)
    if any(original[k] != v[k] for k in original if k != "title"):
        fail(
            409, "Stored provider transcript differs from validated response evidence."
        )
    return req, v


def make_plan(c, settings, user, body, *, correction=None):
    uid = user["id"]
    g, s, rev, a, parts, text, lang, provenance = generated(
        c, uid, body.generation_id, body.asset_id
    )
    if bool(body.story_id) != bool(body.variant_id):
        fail(422, "Specify both story and approved narration, or neither.")
    if not body.story_id and body.share_with_story_reviewers:
        fail(422, "Only a newsroom story can share verification evidence.")
    if body.story_id:
        if body.claims:
            fail(422, "Newsroom claims come from the approved source.")
        source, var, claims = source_claims(
            c, user, body.story_id, body.variant_id, text, lang, correction=correction
        )
        source_version, source_checksum = source["version"], source["checksum"]
        approved_script_checksum = var["checksum"]
    else:
        if s["current_version"] != rev["version"]:
            fail(
                409,
                "Studio script version has changed; select current generated narration.",
            )
        claims = [x.model_dump() for x in body.claims]
        source_version = source_checksum = None
        approved_script_checksum = rev["checksum"]
    if correction is not None:
        claims = correction["claims"]
    if len({x["key"] for x in claims}) != len(claims):
        fail(422, "Use distinct claim keys.")
    if any(text.count(x["binding"]) != 1 for x in claims):
        fail(422, "Each claim needs a unique exact binding in the spoken script.")
    if not claims:
        fail(422, "Add at least one reviewed expected claim before screening.")
    if body.transcript_id:
        req, v = transcript(c, uid, body.transcript_id, a["id"])
        cfg = json.loads(req["configuration"])
        if cfg["language"] not in {lang, "unknown"}:
            fail(422, "Transcription language selection differs from narration.")
        requests = 0
    else:
        cfg = AsrPlan(
            asset_id=a["id"],
            language=lang,
            mode="verbatim",
            timestamp_granularity="word",
        ).model_dump(mode="json")
        _, bounds, _, _ = asr.plan(c, settings, user, AsrPlan.model_validate(cfg))
        requests = len(bounds)
    payload = {
        "generation_id": g["id"],
        "asset_id": a["id"],
        "audio_checksum": a["checksum"],
        "analysis_checksum": a["analysis_checksum"],
        "duration_ms": a["duration_ms"],
        "audio_provenance": provenance,
        "studio_script_id": s["id"],
        "studio_revision_id": rev["id"],
        "studio_revision": rev["version"],
        "studio_checksum": rev["checksum"],
        "story_id": body.story_id,
        "variant_id": body.variant_id,
        "source_version": source_version,
        "source_checksum": source_checksum,
        "approved_script_checksum": approved_script_checksum,
        "script": text,
        "language": lang,
        "claims": claims,
        "date_order": body.date_order,
        "share_with_story_reviewers": body.share_with_story_reviewers,
        "generation_parts": [
            {"input": x["input"], "job": x["job"], "audio_asset": x["audio_asset"]}
            for x in parts
        ],
        "asr_configuration": cfg,
        "transcript_id": body.transcript_id,
        "transcript_checksum": v["checksum"] if body.transcript_id else None,
        "requests": requests,
        "algorithm": ALGORITHM,
    }
    return payload


def submit(c, settings, user, body, *, correction=None, parent=None):
    uid = user["id"]
    old = c.execute(
        "SELECT * FROM speech_verification_runs WHERE owner=? AND key=?",
        (uid, body.idempotency_key),
    ).fetchone()
    if old:
        if old["input_checksum"] != body.plan_checksum:
            fail(409, "Verification key was used for another plan.")
        return view(c, user, dict(old))
    p = make_plan(c, settings, user, body, correction=correction)
    sha = digest(dumps(p))
    if sha != body.plan_checksum:
        fail(409, "Refresh and approve the exact verification plan.")
    old = c.execute(
        "SELECT * FROM speech_verification_runs WHERE owner=? AND input_checksum=? AND parent IS ?",
        (uid, sha, parent),
    ).fetchone()
    if old:
        return view(c, user, dict(old))
    if (
        c.execute(
            "SELECT count(*) FROM speech_verification_runs WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= 500
    ):
        fail(409, "Verification history limit reached.")
    if p["transcript_id"]:
        req, _ = transcript(c, uid, p["transcript_id"], p["asset_id"])
        reqid = req["id"]
    else:
        if (
            not body.permits_provider_processing
            or not body.confirms_free_credits_and_no_billing
        ):
            fail(
                422,
                "Explicit processing rights and confirmed sufficient free credits, no billing liability, are required.",
            )
        if not foundation_ready(settings, user):
            fail(503, "Live provider access or confirmed free credits unavailable.")
        if p["requests"] > max(0, settings.foundation_call_cap - reserved_calls(c)):
            fail(409, "Not enough local provider request reservations.")
        q = asr.submit(
            c,
            settings,
            user,
            AsrSubmit(
                **p["asr_configuration"],
                idempotency_key="verify:" + sha[:48],
                permits_provider_processing=True,
                confirms_free_credits_and_no_billing=True,
            ),
        )
        reqid = q["id"]
    rid = ident()
    a = audio.owned(c, uid, p["asset_id"])
    c.execute(
        """INSERT INTO speech_verification_runs
       (id,owner,workspace,generation,asset,story,variant,source_version,source_checksum,script_checksum,request,input,input_checksum,algorithm,key,created,parent,correction)
       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            rid,
            uid,
            a["workspace"],
            p["generation_id"],
            p["asset_id"],
            p["story_id"],
            p["variant_id"],
            p["source_version"],
            p["source_checksum"],
            p["approved_script_checksum"],
            reqid,
            dumps(p),
            sha,
            ALGORITHM,
            body.idempotency_key,
            now(),
            parent,
            correction["id"] if correction else None,
        ),
    )
    row = load(c, user, rid)
    refresh(c, row)
    return view(c, user, load(c, user, rid))


def load(c, user, rid):
    row = c.execute(
        "SELECT * FROM speech_verification_runs WHERE id=?", (rid,)
    ).fetchone()
    if not row:
        fail(404, "Verification run not found.")
    row = dict(row)
    p = check_json(row["input"], row["input_checksum"])
    if row["owner"] != user["id"]:
        if row["story"] and p["share_with_story_reviewers"]:
            newsroom.access(c, user["id"], row["story"])
        elif (
            not row["story"]
            and c.execute(
                "SELECT 1 FROM speech_verification_invites WHERE run=? AND reviewer=? AND revoked=0 AND expires>?",
                (rid, user["id"], int(time.time())),
            ).fetchone()
        ):
            pass
        else:
            fail(404, "Verification run not found.")
    return row


def stale(c, row):
    p = check_json(row["input"], row["input_checksum"])
    _g, s, rev, a, _parts, text, _lang, provenance = generated(
        c, row["owner"], row["generation"], row["asset"]
    )
    if (
        rev["checksum"] != p["studio_checksum"]
        or a["checksum"] != p["audio_checksum"]
        or text != p["script"]
        or provenance != p["audio_provenance"]
    ):
        fail(409, "Verification generation evidence has changed.")
    if s["current_version"] != rev["version"]:
        return True
    if not row["story"]:
        return False
    story = c.execute(
        "SELECT * FROM news_stories WHERE id=?", (row["story"],)
    ).fetchone()
    var = newsroom.get_variant(c, row["story"], row["variant"])
    if (
        newsroom.is_archived(c, row["story"])
        or story["current_version"] != row["source_version"]
    ):
        return True
    try:
        current, _ = newsroom.current_source_for_variant(c, story, var)
    except HTTPException:
        return True
    return (
        current["checksum"] != row["source_checksum"]
        or not newsroom.script_approval(c, var)
        or var["checksum"] != row["script_checksum"]
    )


def timed_region(revision, finding):
    span = finding.get("span")
    if span is None:
        return None
    a, b = span
    tokens = lex(revision["text"])
    word_items = revision["words"]
    expanded = [(x, t[0]) for x in word_items for t in lex(x["text"])]
    if [w[0] for w in tokens] == [w for _, w in expanded] and expanded:
        matched = [
            item for (_, i, j), (item, _) in zip(tokens, expanded) if i < b and a < j
        ]
        if matched and all(
            x["start_ms"] is not None and x["end_ms"] is not None for x in matched
        ):
            return {
                "start_ms": min(x["start_ms"] for x in matched),
                "end_ms": max(x["end_ms"] for x in matched),
                "timing": "actual_provider_word",
            }
    excerpt = finding.get("observed")
    # A unique cue containing the exact observed phrase provides a real, broader
    # interval. Do not infer duration or align by arbitrary character percentage.
    found = [
        x
        for x in revision["cues"]
        if excerpt
        and excerpt in x["text"]
        and x["start_ms"] is not None
        and x["end_ms"] is not None
    ]
    if len(found) == 1:
        return {
            "start_ms": found[0]["start_ms"],
            "end_ms": found[0]["end_ms"],
            "timing": "actual_provider_cue_contains_phrase",
        }
    return None


def refresh(c, row):
    if row["result_checksum"]:
        return
    q = asr.request_view(c, asr.request_row(c, row["owner"], row["request"]))
    if q["status"] != "completed":
        return
    p = check_json(row["input"], row["input_checksum"])
    _req, v = transcript(c, row["owner"], q["transcript_id"], row["asset"])
    results = []
    for claim in p["claims"]:
        f = screen(p["script"], claim, v["text"], p["date_order"])
        f["region"] = timed_region(v, f)
        f["source_excerpt"] = claim.get("excerpt")
        results.append(f)
    # A whole-script exact lexical equality is evidence of a screen only.
    # Differences outside typed anchors may be a paraphrase or an ASR issue.
    if [x[0] for x in lex(p["script"])] != [x[0] for x in lex(v["text"])]:
        results.append(
            {
                "claim_key": "whole_script",
                "kind": "meaning",
                "binding": p["script"],
                "expected": None,
                "observed": v["text"][:4000],
                "status": "transcription_uncertainty",
                "reason": "script_transcript_differ_manual_semantic_review_required",
                "category": "potential_meaning_change_or_asr_difference",
                "region": None,
            }
        )
    for i, f in enumerate(results):
        c.execute(
            "INSERT INTO speech_verification_findings VALUES(?,?,?,?,?)",
            (ident(), row["id"], i, dumps(f), digest(dumps(f))),
        )
    c.execute(
        "UPDATE speech_verification_runs SET transcript=?,transcript_checksum=?,result_checksum=? WHERE id=?",
        (q["transcript_id"], v["checksum"], digest(dumps(results)), row["id"]),
    )


def findings(c, row):
    out = []
    for f in c.execute(
        "SELECT * FROM speech_verification_findings WHERE run=? ORDER BY ordinal",
        (row["id"],),
    ):
        p = check_json(f["payload"], f["checksum"])
        reviews = []
        for r in c.execute(
            "SELECT * FROM speech_verification_reviews WHERE finding=? ORDER BY version",
            (f["id"],),
        ):
            v = check_json(r["payload"], r["checksum"])
            reviews.append(
                {
                    **v,
                    "version": r["version"],
                    "reviewer": r["reviewer"],
                    "independent": bool(r["independent"]),
                    "created": r["created"],
                }
            )
        independent = {}
        for r in reviews:
            if r["independent"]:
                independent[r["reviewer"]] = (
                    "no_speech_error_heard"
                    if r["decision"]
                    in {"dismissed_discrepancy", "no_speech_error_heard"}
                    else r["decision"]
                )
        states = set(independent.values())
        status = (
            "human_confirmed_speech_error"
            if states == {"confirmed_speech_error"}
            else (
                "screening_passed"
                if p["status"] == "screening_passed"
                else "human_dismissed_discrepancy"
            )
            if states == {"no_speech_error_heard"}
            else "transcription_uncertainty"
            if states
            else p["status"]
        )
        corrections = [
            dict(x)
            for x in c.execute(
                "SELECT id,checksum,approval,generation,retest,created FROM speech_verification_corrections WHERE finding=? ORDER BY created,id",
                (f["id"],),
            )
        ]
        out.append(
            {
                "id": f["id"],
                "checksum": f["checksum"],
                "screen": p,
                "status": status,
                "independent_match": states == {"no_speech_error_heard"},
                "workflow_status": "correction_proposed" if corrections else None,
                "reviews": reviews,
                "corrections": corrections,
            }
        )
    if (
        row["result_checksum"]
        and digest(dumps([x["screen"] for x in out])) != row["result_checksum"]
    ):
        fail(409, "Verification finding set checksum mismatch.")
    return out


def view(c, user, row):
    p = check_json(row["input"], row["input_checksum"])
    q = asr.request_view(c, asr.request_row(c, row["owner"], row["request"]))
    ff = findings(c, row)
    old = stale(c, row)
    status = (
        "stale"
        if old
        else "not_evaluated"
        if not row["result_checksum"]
        else "screening_passed"
    )
    if row["result_checksum"] and not old:
        for label in (
            "human_confirmed_speech_error",
            "potential_discrepancy",
            "ambiguous_source",
            "transcription_uncertainty",
        ):
            if any(x["status"] == label for x in ff):
                status = label
                break
    # Correction verified means independent review of fresh retest of every finding,
    # no unresolved discrepancy; never auto-approved for release.
    retest_evidence = None
    if row["parent"]:
        previous = c.execute(
            "SELECT * FROM speech_verification_runs WHERE id=?", (row["parent"],)
        ).fetchone()
        prev = check_json(previous["input"], previous["input_checksum"])
        old_jobs = {x["job"]["id"] for x in prev["generation_parts"]}
        new_jobs = {x["job"]["id"] for x in p["generation_parts"]}
        same_audio = prev["audio_checksum"] == p["audio_checksum"]
        retest_evidence = {
            "same_audio_bytes": same_audio,
            "fresh_generation_jobs": not bool(old_jobs & new_jobs),
        }
        if (
            status == "screening_passed"
            and ff
            and all(x["independent_match"] for x in ff)
        ):
            status = (
                "correction_verified"
                if not same_audio and retest_evidence["fresh_generation_jobs"]
                else "transcription_uncertainty"
            )
    evidence = None
    if row["transcript"]:
        _, v = transcript(c, row["owner"], row["transcript"], row["asset"])
        if v["checksum"] != row["transcript_checksum"]:
            fail(409, "Pinned transcript checksum changed.")
        evidence = {
            "id": row["transcript"],
            "checksum": v["checksum"],
            "text": v["text"],
            "metadata": v["metadata"],
        }
    # Official release state is a separate existing exact byte-checked manifest.
    release = None
    if row["story"] and not old and ff and all(x["independent_match"] for x in ff):
        for r in c.execute(
            "SELECT id,manifest,checksum FROM news_releases WHERE story=? AND source_version=?",
            (row["story"], row["source_version"]),
        ):
            m = check_json(r["manifest"], r["checksum"])
            if any(
                x.get("script_checksum") == row["script_checksum"]
                and x.get("audio_sha256") == p["audio_checksum"]
                for x in m.get("segments", [])
            ):
                from ..newsroom.production import prepare_release

                current_story = c.execute(
                    "SELECT * FROM news_stories WHERE id=?", (row["story"],)
                ).fetchone()
                active = prepare_release(c, current_story)
                if active["ready"] and active["approval_checksum"] == r["checksum"]:
                    release = r["id"]
                    status = "approved_for_release"
                    break
    return {
        "id": row["id"],
        "created": row["created"],
        "owner": row["owner"] == user["id"],
        "stale": old,
        "status": status,
        "input": p,
        "input_checksum": row["input_checksum"],
        "result_checksum": row["result_checksum"],
        "request_status": q["status"],
        "retest_evidence": retest_evidence,
        "transcript": evidence,
        "findings": ff,
        "parent": row["parent"],
        "correction": row["correction"],
        "release_id": release,
        "scope": "ASR and contextual screens are candidate evidence; an independent listener must adjudicate exact recordings. Release authorization remains separate.",
    }


def load_finding(c, user, fid):
    f = c.execute(
        "SELECT * FROM speech_verification_findings WHERE id=?", (fid,)
    ).fetchone()
    if not f:
        fail(404, "Finding not found.")
    return load(c, user, f["run"]), dict(f)


def review(c, user, fid, body):
    row, f = load_finding(c, user, fid)
    p = check_json(row["input"], row["input_checksum"])
    if stale(c, row):
        fail(409, "Verification is stale; create a current run.")
    if (
        body.finding_checksum != f["checksum"]
        or body.audio_checksum != p["audio_checksum"]
        or body.transcript_checksum != row["transcript_checksum"]
    ):
        fail(409, "Review does not pin the exact evidence.")
    played = c.execute(
        "SELECT asset_checksum FROM speech_verification_served WHERE run=? AND listener=?",
        (row["id"], user["id"]),
    ).fetchone()
    if not played or played[0] != p["audio_checksum"]:
        fail(
            409,
            "Play the actual recording in the verification workspace before recording a verdict.",
        )
    ver = (
        c.execute(
            "SELECT coalesce(max(version),0) FROM speech_verification_reviews WHERE finding=?",
            (fid,),
        ).fetchone()[0]
        + 1
    )
    if ver > 100:
        fail(409, "Review history limit reached.")
    v = body.model_dump(mode="json")
    if (
        v["decision"] == "dismissed_discrepancy"
        and check_json(f["payload"], f["checksum"])["status"] == "screening_passed"
    ):
        v["decision"] = "no_speech_error_heard"
    c.execute(
        "INSERT INTO speech_verification_reviews VALUES(?,?,?,?,?,?,?,?)",
        (
            fid,
            ver,
            user["id"],
            v["decision"],
            int(user["id"] != row["owner"] and body.independent_listener),
            dumps(v),
            digest(dumps(v)),
            now(),
        ),
    )
    return view(c, user, row)


def correction_row(c, user, fid, cid):
    row, f = load_finding(c, user, fid)
    if row["owner"] != user["id"]:
        fail(403, "Only the generation owner may prepare or execute a correction.")
    if stale(c, row):
        fail(409, "Original verification is stale; review the current source first.")
    cr = c.execute(
        "SELECT * FROM speech_verification_corrections WHERE id=? AND finding=? AND owner=?",
        (cid, fid, user["id"]),
    ).fetchone()
    if not cr:
        fail(404, "Correction not found.")
    p = check_json(cr["payload"], cr["checksum"])
    return row, f, dict(cr), p


def correction_view(cr, p):
    return {
        "id": cr["id"],
        "checksum": cr["checksum"],
        "draft": p,
        "approved": bool(cr["approval"]),
        "generation_id": cr["generation"],
        "retest_id": cr["retest"],
        "created": cr["created"],
    }


def propose(c, settings, user, fid, body):
    row, f = load_finding(c, user, fid)
    p = check_json(row["input"], row["input_checksum"])
    if row["owner"] != user["id"]:
        fail(403, "Only the producer may save a proposed correction.")
    if stale(c, row):
        fail(409, "Original verification is stale.")
    if (
        c.execute(
            "SELECT count(*) FROM speech_verification_corrections WHERE finding=?",
            (fid,),
        ).fetchone()[0]
        >= 20
    ):
        fail(409, "Correction history limit reached.")
    original = check_json(f["payload"], f["checksum"])
    # Default is a narrow, supported delivery-adjustment suggestion. It never
    # invents a new claim or assures that changing the setting fixes speech.
    text = body.text or p["script"]
    bindings = body.bindings or {x["key"]: x["binding"] for x in p["claims"]}
    if set(bindings) != {x["key"] for x in p["claims"]}:
        fail(422, "Preserve every original claim binding.")
    claims = [{**x, "binding": bindings[x["key"]]} for x in p["claims"]]
    for claim in claims:
        if (
            len(claim["binding"]) > 250
            or not claim["binding"]
            or text.count(claim["binding"]) != 1
        ):
            fail(422, "Corrected claims need unique exact renderings.")
        prior = next(x for x in p["claims"] if x["key"] == claim["key"])
        if prior["binding"] != claim["binding"]:
            # Numeric/typed equivalent rewrites only; literal names and language
            # changes require a revised source/script and new editorial approval.
            old = canonical(prior["binding"], prior["kind"], p["date_order"])
            new = canonical(claim["binding"], claim["kind"], p["date_order"])
            if old[0] is None or new != old:
                fail(
                    422,
                    "Changed binding does not have the same unambiguous normalized meaning.",
                )
        # A different contextual claim position is manually attested below.
    first = p["generation_parts"][0]["input"]
    controls = (
        "model",
        "sample_rate",
        "language",
        "voice",
        "pace",
        "pitch",
        "loudness",
    )
    if any(
        any(part["input"][k] != first[k] for k in controls)
        for part in p["generation_parts"]
    ):
        fail(422, "Correct one generation segment with uniform voice settings.")
    pace = body.pace if body.pace is not None else first["pace"]
    pitch = body.pitch if body.pitch is not None else first["pitch"]
    loudness = body.loudness if body.loudness is not None else first["loudness"]
    if (
        body.text is None
        and body.pace is None
        and body.pitch is None
        and body.loudness is None
    ):
        pace = round(max(0.5, first["pace"] - 0.1), 2) if first["pace"] > 0.5 else 0.6
    if text == p["script"] and all(
        (pace == first["pace"], pitch == first["pitch"], loudness == first["loudness"])
    ):
        fail(
            422,
            "Specify a meaningful bounded rewrite or a supported settings adjustment.",
        )
    draft = studio.verify_draft(
        settings,
        {
            "title": "Verification correction",
            "model": first["model"],
            "sample_rate": first["sample_rate"],
            "segments": [
                {
                    "text": text,
                    "voice": first["voice"],
                    "language": first["language"],
                    "pace": pace,
                    "pitch": pitch,
                    "loudness": loudness,
                }
            ],
            "glossary": [],
        },
    )
    entries = studio.plan(settings, draft)
    payload = {
        "run": row["id"],
        "finding": fid,
        "finding_checksum": f["checksum"],
        "source_checksum": p["source_checksum"],
        "original_script_checksum": row["script_checksum"],
        "original_claims": p["claims"],
        "text": text,
        "claims": claims,
        "bindings": bindings,
        "generation_draft": draft,
        "planned_inputs": entries,
        "requests": len(entries),
        "note": body.note,
        "screen_status_at_proposal": original["status"],
        "scope": "Correction draft, not a verified fix. Changed non-claim context requires independent editorial and listening review.",
    }
    cid = ident()
    sha = digest(dumps(payload))
    ts = now()
    c.execute(
        "INSERT INTO speech_verification_corrections(id,finding,owner,payload,checksum,created,actor) VALUES(?,?,?,?,?,?,?)",
        (cid, fid, user["id"], dumps(payload), sha, ts, user["id"]),
    )
    return correction_view(
        {
            "id": cid,
            "checksum": sha,
            "created": ts,
            "approval": None,
            "generation": None,
            "retest": None,
        },
        payload,
    )


def apply(c, user, fid, body):
    _row, _f, cr, p = correction_row(c, user, fid, body.correction_id)
    if body.correction_checksum != cr["checksum"]:
        fail(409, "Correction draft changed.")
    if not cr["approval"]:
        c.execute(
            "UPDATE speech_verification_corrections SET approval=?,approval_actor=? WHERE id=?",
            (now(), user["id"], cr["id"]),
        )
        cr["approval"] = now()
    return correction_view(cr, p)


def regenerate(c, settings, user, fid, body):
    row, _f, cr, p = correction_row(c, user, fid, body.correction_id)
    if not cr["approval"] or body.correction_checksum != cr["checksum"]:
        fail(409, "Apply and attest the exact correction draft first.")
    if cr["generation"]:
        return correction_view(cr, p)
    if not foundation_ready(settings, user):
        fail(503, "Live provider access or free credits unavailable.")
    draft = studio.verify_draft(settings, p["generation_draft"])
    entries = studio.plan(settings, draft)
    if entries != p["planned_inputs"]:
        fail(409, "Model settings changed since review; create a new correction draft.")
    if len(entries) > max(0, settings.foundation_call_cap - reserved_calls(c)):
        fail(409, "Provider request reservation limit reached.")
    ss = studio.save(
        c, settings, user["id"], StudioCreate(workspace_id=row["workspace"], **draft)
    )
    sr = studio.owned_script(c, user["id"], ss["id"])
    revision = studio.version(c, sr)
    g = studio.create_generation(
        c, settings, user, sr, revision, "verification-correction:" + cr["id"], entries
    )
    c.execute(
        "UPDATE speech_verification_corrections SET generation=? WHERE id=?",
        (g["id"], cr["id"]),
    )
    cr["generation"] = g["id"]
    return correction_view(cr, p)


def retest(c, settings, user, fid, body):
    from .contracts import Plan, Run

    row, _f, cr, p = correction_row(c, user, fid, body.correction_id)
    if not cr["generation"]:
        fail(409, "Regenerate and complete the correction recording first.")
    if cr["retest"]:
        return view(c, user, load(c, user, cr["retest"]))
    g = studio.generation_view(
        c, studio.owned_generation(c, user["id"], cr["generation"])
    )
    if g["status"] != "completed" or not g["assembled_asset"]:
        return {"generation": g, "status": "waiting_for_corrected_audio"}
    prior = check_json(row["input"], row["input_checksum"])
    correction = {**p, "id": cr["id"]}
    b = Plan(
        generation_id=g["id"],
        asset_id=g["assembled_asset"],
        story_id=row["story"],
        variant_id=row["variant"],
        date_order=prior["date_order"],
        share_with_story_reviewers=prior["share_with_story_reviewers"],
        claims=[]
        if row["story"]
        else [
            {
                k: v
                for k, v in x.items()
                if k in {"key", "kind", "value", "binding", "unit"}
            }
            for x in p["claims"]
        ],
    )
    plan = make_plan(c, settings, user, b, correction=correction)
    sha = digest(dumps(plan))
    if body.plan_checksum is None:
        return {
            "plan": plan,
            "checksum": sha,
            "remaining_local_request_slots": max(
                0, settings.foundation_call_cap - reserved_calls(c)
            ),
        }
    if body.plan_checksum != sha:
        fail(409, "Correction verification plan changed.")
    b = Run(
        **b.model_dump(),
        idempotency_key=body.idempotency_key,
        plan_checksum=sha,
        confirms_exact_script_and_claims=True,
        permits_provider_processing=body.permits_provider_processing,
        confirms_free_credits_and_no_billing=body.confirms_free_credits_and_no_billing,
    )
    result = submit(c, settings, user, b, correction=correction, parent=row["id"])
    c.execute(
        "UPDATE speech_verification_corrections SET retest=? WHERE id=?",
        (result["id"], cr["id"]),
    )
    return result


def invite(c, user, rid):
    row = load(c, user, rid)
    if row["story"]:
        fail(
            422,
            "Use existing newsroom reviewer invitations for an explicitly shared story verification.",
        )
    if row["owner"] != user["id"] or stale(c, row):
        fail(403, "Only the current standalone run's owner may invite a reviewer.")
    if (
        c.execute(
            "SELECT count(*) FROM speech_verification_invites WHERE run=?", (rid,)
        ).fetchone()[0]
        >= 100
    ):
        fail(409, "Invite history limit reached.")
    token = secrets.token_urlsafe(32)
    iid = ident()
    c.execute(
        "INSERT INTO speech_verification_invites(id,run,token_digest,owner,expires,created) VALUES(?,?,?,?,?,?)",
        (iid, rid, digest(token), user["id"], int(time.time()) + 86400, now()),
    )
    return {
        "id": iid,
        "code": token,
        "expires_in_seconds": 86400,
        "scope": "Share manually only with the intended independent reviewer; access to this exact run and recording only.",
    }


def claim_invite(c, user, code):
    row = c.execute(
        "SELECT * FROM speech_verification_invites WHERE token_digest=? AND revoked=0 AND expires>?",
        (digest(code), int(time.time())),
    ).fetchone()
    if not row or row["reviewer"] or row["owner"] == user["id"]:
        fail(404, "Invite unavailable.")
    c.execute(
        "UPDATE speech_verification_invites SET reviewer=? WHERE id=?",
        (user["id"], row["id"]),
    )
    return {"run_id": row["run"]}


def revoke(c, user, rid, iid):
    row = load(c, user, rid)
    if row["owner"] != user["id"]:
        fail(403, "Only the owner may revoke invitations.")
    if not c.execute(
        "UPDATE speech_verification_invites SET revoked=1 WHERE id=? AND run=? AND owner=? AND revoked=0",
        (iid, rid, user["id"]),
    ).rowcount:
        fail(404, "Invite unavailable.")
    return {"revoked": True}
