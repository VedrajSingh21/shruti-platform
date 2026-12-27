"""Versioned editing service with bounded local processing and atomic history."""

from __future__ import annotations

import contextlib
import json
import tempfile
import threading
from pathlib import Path

from fastapi import HTTPException

from ..audio_library import media, store
from ..db import digest, dumps, ident, now
from . import dsp

EDIT_SLOTS = threading.BoundedSemaphore(2)
DISCLOSURE = "Processed derivative; not the original source recording. Review and disclose all edits for editorial use."


@contextlib.contextmanager
def capacity():
    if not EDIT_SLOTS.acquire(False):
        raise HTTPException(429, "Audio refinement processor busy. Try again shortly.")
    try:
        yield
    finally:
        EDIT_SLOTS.release()


def pins(c, uid, request):
    a = store.owned(c, uid, request.asset_id)
    data = [a]
    if request.secondary_asset_id:
        b = store.owned(c, uid, request.secondary_asset_id, a["workspace"])
        if (
            request.operation == "replace_region"
            and b["source_type"] != "provider_generated"
        ):
            raise HTTPException(
                422, "Replacement must be an actual provider-generated audio asset."
            )
        data.append(b)
    for row in data:
        store.verify_version(c, row)
    return data


def prepare(db, settings, uid, request, directory):
    with db.connect() as c:
        inputs = pins(c, uid, request)
        rate = min(48000, inputs[0]["sample_rate"])
        channels = min(2, inputs[0]["channels"])
        for i, row in enumerate(inputs):
            if (
                row["duration_ms"]
                > min(dsp.MAX_SECONDS, settings.audio_max_seconds) * 1000
            ):
                raise HTTPException(
                    413,
                    "Refinement supports recordings up to 180 seconds; trim a bounded region in Audio Library first.",
                )
            store.materialize(c, row["original"], directory / f"input-{i}.media")
    audio = dsp.decode_pcm(
        settings,
        directory / "input-0.media",
        directory / "decoded-0.wav",
        rate,
        channels,
    )
    secondary = (
        dsp.decode_pcm(
            settings,
            directory / "input-1.media",
            directory / "decoded-1.wav",
            rate,
            channels,
        )
        if len(inputs) > 1
        else None
    )
    outputs, details = dsp.apply(settings, request, audio, rate, directory, secondary)
    details["input_sample_rates"] = [x["sample_rate"] for x in inputs]
    details["input_channels"] = [x["channels"] for x in inputs]
    details["resampled_or_downmixed"] = any(
        x["sample_rate"] != rate or x["channels"] != channels for x in inputs
    )
    files = []
    details["output_measurements"] = []
    for i, array in enumerate(outputs):
        path = directory / f"output-{i}.wav"
        dsp.write_pcm(path, array, rate)
        size, sha = media.file_hash(path)
        details["output_measurements"].append(
            dsp.measurements(dsp.read_pcm(path, rate, channels))
        )
        if size > settings.audio_upload_mib * 1024 * 1024:
            raise HTTPException(413, "Processed file exceeds the upload size limit.")
        files.append(
            {
                "path": path,
                "size": size,
                "checksum": sha,
                "frames": len(array),
                "duration_ms": round(len(array) * 1000 / rate),
            }
        )
    if request.preview_checksum and (
        request.preview_part >= len(files)
        or files[request.preview_part]["checksum"] != request.preview_checksum
    ):
        raise HTTPException(
            409, "The processed bytes differ from the reviewed preview; preview again."
        )
    return inputs, files, details


def prepare_analysis(settings, file, directory, i):
    analysis = directory / f"analysis-{i}.wav"
    info = media.decode(settings, file["path"], analysis)
    size, sha = media.file_hash(analysis)
    file.update(
        {
            "analysis_path": analysis,
            "analysis_size": size,
            "analysis_checksum": sha,
            "info": info,
        }
    )


def check_same(c, uid, inputs):
    checked = []
    for original in inputs:
        row = store.owned(c, uid, original["id"], original["workspace"])
        store.verify_version(c, row)
        if any(
            row[k] != original[k]
            for k in (
                "checksum",
                "analysis_checksum",
                "size",
                "analysis_size",
                "lineage",
            )
        ):
            raise HTTPException(409, "Input changed after the edit was prepared.")
        checked.append(row)
    return checked


def quota(c, settings, uid, outputs):
    count = c.execute(
        "SELECT count(*) FROM library_audio WHERE owner=?", (uid,)
    ).fetchone()[0]
    used = c.execute(
        "SELECT coalesce(sum(size+analysis_size),0) FROM library_audio WHERE owner=?",
        (uid,),
    ).fetchone()[0]
    if (
        count + len(outputs) > 1000
        or used + sum(o["size"] + o["analysis_size"] for o in outputs)
        > settings.audio_storage_mib * 1024 * 1024
    ):
        raise HTTPException(409, "Audio library storage or asset quota exhausted.")


def next_version(c, primary):
    return (
        c.execute(
            "SELECT max(version) FROM library_audio WHERE workspace=? AND lineage=?",
            (primary["workspace"], primary["lineage"]),
        ).fetchone()[0]
        + 1
    )


def persist_asset(
    c,
    uid,
    primary,
    file,
    oid,
    version,
    title,
    declared,
    *,
    original_ref=None,
    analysis_ref=None,
):
    aid = ident()
    ts = now()
    info = file["info"]
    original_ref = (
        original_ref
        if original_ref is not None
        else store.add_blob(c, file["path"], file["size"], file["checksum"])
    )
    analysis_ref = (
        analysis_ref
        if analysis_ref is not None
        else store.add_blob(
            c, file["analysis_path"], file["analysis_size"], file["analysis_checksum"]
        )
    )
    filename = f"edited-{aid}.{info.get('ext', 'wav')}"
    c.execute(
        """INSERT INTO library_audio(id,workspace,owner,original,analysis,filename,display_name,description,
               source_type,declared_source,mime,codec,duration_ms,sample_rate,channels,bitrate,size,checksum,
               analysis_checksum,analysis_size,rights_confirmed,consent,tags,collection,lineage,parent,version,source_ref,waveform,created,updated)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?)""",
        (
            aid,
            primary["workspace"],
            uid,
            original_ref,
            analysis_ref,
            filename,
            title[:120],
            DISCLOSURE,
            "processed",
            declared,
            info["mime"],
            info["codec"],
            info["duration_ms"],
            info["sample_rate"],
            info["channels"],
            info["bitrate"],
            file["size"],
            file["checksum"],
            file["analysis_checksum"],
            file["analysis_size"],
            DISCLOSURE,
            "[]",
            None,
            primary["lineage"],
            primary["id"],
            version,
            oid,
            dumps(info["waveform"]),
            ts,
            ts,
        ),
    )
    return store.owned(c, uid, aid)


def record(c, uid, inputs, outputs, oid, op, params):
    created = now()
    ctx = {
        "id": oid,
        "created": created,
        "workspace_id": inputs[0]["workspace"],
        "operation": op,
        "algorithm": dsp.ALGORITHM,
        "params": params,
        "inputs": [{"asset": x["id"], "checksum": x["checksum"]} for x in inputs],
        "outputs": [{"asset": x["id"], "checksum": x["checksum"]} for x in outputs],
        "disclosure": DISCLOSURE,
    }
    c.execute(
        "INSERT INTO audio_refinement_operations VALUES(?,?,?,?,?,?,?,?)",
        (
            oid,
            uid,
            inputs[0]["workspace"],
            op,
            dsp.ALGORITHM,
            dumps(params),
            digest(dumps(ctx)),
            created,
        ),
    )
    for table, rows in (
        ("audio_refinement_inputs", inputs),
        ("audio_refinement_outputs", outputs),
    ):
        for i, x in enumerate(rows):
            c.execute(
                f"INSERT INTO {table} VALUES(?,?,?,?)", (oid, i, x["id"], x["checksum"])
            )
    return {**ctx, "id": oid, "checksum": digest(dumps(ctx))}


def commit(db, settings, uid, request):
    with capacity(), tempfile.TemporaryDirectory(prefix="shruti-edit-") as folder:
        directory = Path(folder)
        inputs, files, details = prepare(db, settings, uid, request, directory)
        for i, file in enumerate(files):
            prepare_analysis(settings, file, directory, i)
        with db.connect(write=True) as c:
            inputs = check_same(c, uid, inputs)
            quota(c, settings, uid, files)
            primary = inputs[0]
            version = next_version(c, primary)
            oid = ident()
            declared = (
                "ai_generated"
                if any(x["declared_source"] == "ai_generated" for x in inputs)
                else primary["declared_source"]
            )
            outs = [
                persist_asset(
                    c,
                    uid,
                    primary,
                    f,
                    oid,
                    version + i,
                    f"{primary['display_name']} · {request.operation.replace('_', ' ')}{(' ' + str(i + 1)) if len(files) > 1 else ''}",
                    declared,
                )
                for i, f in enumerate(files)
            ]
            params = {
                **request.model_dump(exclude={"preview_checksum"}),
                "actual": details,
            }
            op = record(c, uid, inputs, outs, oid, request.operation, params)
            return {
                "operation": op,
                "outputs": [store.view(c, row, True) for row in outs],
            }


def restore(db, settings, uid, aid, body):
    with db.connect(write=True) as c:
        base = store.owned(c, uid, aid)
        prior = store.owned(c, uid, body.version_id, base["workspace"])
        if prior["lineage"] != base["lineage"] or prior["id"] == base["id"]:
            raise HTTPException(
                422, "Choose a different version of the same recording lineage."
            )
        check_same(c, uid, [base, prior])
        quota(c, settings, uid, [prior])
        info = {
            k: prior[k]
            for k in (
                "mime",
                "codec",
                "duration_ms",
                "sample_rate",
                "channels",
                "bitrate",
            )
        }
        info["waveform"] = json.loads(prior["waveform"])
        info["ext"] = {
            "audio/wav": "wav",
            "audio/flac": "flac",
            "audio/mpeg": "mp3",
            "audio/aac": "aac",
            "audio/mp4": "m4a",
            "audio/ogg": "ogg",
            "audio/webm": "webm",
            "video/mp4": "mp4",
            "video/webm": "webm",
            "video/quicktime": "mov",
        }.get(prior["mime"], "bin")
        # Immutable existing media references can be shared; deletion guard retains them.
        # To avoid shared BLOB deletion by legacy code, copy actual bytes atomically.
        with tempfile.TemporaryDirectory(prefix="shruti-restore-") as folder:
            path = Path(folder) / "original"
            analysis = Path(folder) / "analysis"
            store.materialize(c, prior["original"], path)
            store.materialize(c, prior["analysis"], analysis)
            file = {**prior, "path": path, "analysis_path": analysis, "info": info}
            oid = ident()
            out = persist_asset(
                c,
                uid,
                base,
                file,
                oid,
                next_version(c, base),
                f"{prior['display_name']} · restored",
                prior["declared_source"],
            )
        op = record(
            c,
            uid,
            [base, prior],
            [out],
            oid,
            "restore",
            {
                "restored_asset": prior["id"],
                "exact_bytes": True,
                "confirm_rights": True,
                "disclose_edit": True,
                "disclosure": DISCLOSURE,
            },
        )
        return {"operation": op, "outputs": [store.view(c, out, True)]}


def history(c, uid, aid):
    row = store.owned(c, uid, aid)
    store.verify_version(c, row)
    rs = c.execute(
        """SELECT o.* FROM audio_refinement_operations o JOIN audio_refinement_outputs x ON x.operation_id=o.id
       JOIN library_audio a ON a.id=x.asset WHERE o.owner=? AND o.workspace=? AND a.lineage=? GROUP BY o.id ORDER BY min(a.version),o.id""",
        (uid, row["workspace"], row["lineage"]),
    ).fetchall()
    result = []
    for r in rs:

        def load_items(table, operation_id=r["id"]):
            items = []
            for x in c.execute(
                f"SELECT asset,checksum FROM {table} WHERE operation_id=? ORDER BY ordinal",
                (operation_id,),
            ):
                a = store.owned(c, uid, x["asset"], row["workspace"])
                if a["checksum"] != x["checksum"]:
                    raise HTTPException(
                        409, "Refinement history has an invalid asset pin."
                    )
                items.append(dict(x))
            return items

        ctx = {
            "id": r["id"],
            "created": r["created"],
            "workspace_id": r["workspace"],
            "operation": r["operation"],
            "algorithm": r["algorithm"],
            "params": json.loads(r["params"]),
            "inputs": load_items("audio_refinement_inputs"),
            "outputs": load_items("audio_refinement_outputs"),
            "disclosure": DISCLOSURE,
        }
        if digest(dumps(ctx)) != r["checksum"]:
            raise HTTPException(409, "Refinement operation record checksum mismatch.")
        result.append(
            {**ctx, "id": r["id"], "checksum": r["checksum"], "created": r["created"]}
        )
    return {
        "asset_id": aid,
        "lineage": row["lineage"],
        "operations": result,
        "disclosure": DISCLOSURE,
    }


def versions(c, uid, aid):
    row = store.owned(c, uid, aid)
    store.verify_version(c, row)
    values = store.view(c, row, True)["versions"]
    return {"asset_id": aid, "lineage": row["lineage"], "versions": values}
