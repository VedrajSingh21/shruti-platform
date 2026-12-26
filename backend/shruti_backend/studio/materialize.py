"""Local-only recovery of validated provider audio into the shared library.

Provider requests are never dispatched from this module. Import and assembly
are idempotent across restarts; failed storage is separate from provider usage.
"""

import tempfile
import wave
from pathlib import Path

from fastapi import HTTPException

from ..audio_library.bridges import import_recording
from ..audio_library.store import ingest, materialize, owned, verify_version
from .service import checked_parts, owned_generation


def join_wavs(db, settings, generation, parts, output):
    # Assemble originals only; no invented breath, tone, silence or resampling.
    # Reject incompatible channels/rate/sample widths instead of silently
    # altering them. The library creates a separate normalized analysis copy.
    expected = None
    frames = 0
    max_bytes = settings.audio_upload_mib * 1024 * 1024
    with tempfile.TemporaryDirectory(prefix="shruti-studio-") as temp:
        path = Path(temp) / "segment.wav"
        with wave.open(str(output), "wb") as target:
            for part in parts:
                with db.connect() as c:
                    row = owned(
                        c,
                        generation["owner"],
                        part["audio_asset"],
                        generation["workspace"],
                    )
                    verify_version(c, row)
                    materialize(c, row["original"], path)
                with wave.open(str(path), "rb") as source:
                    params = (
                        source.getnchannels(),
                        source.getsampwidth(),
                        source.getframerate(),
                        source.getcomptype(),
                    )
                    if expected is None:
                        expected = params
                        target.setnchannels(params[0])
                        target.setsampwidth(params[1])
                        target.setframerate(params[2])
                    if params != expected or params[3] != "NONE":
                        raise HTTPException(
                            409, "Provider segments have incompatible PCM formats."
                        )
                    n = source.getnframes()
                    frames += n
                    if (
                        frames * params[0] * params[1] + 44 > max_bytes
                        or frames / params[2] > settings.audio_max_seconds
                    ):
                        raise HTTPException(
                            413, "Combined recording exceeds configured audio limits."
                        )
                    remaining = n
                    while remaining:
                        count = min(remaining, 32768)
                        raw = source.readframes(count)
                        if len(raw) != count * params[0] * params[1]:
                            raise HTTPException(409, "Incomplete audio segment.")
                        target.writeframesraw(raw)
                        remaining -= count


def reconcile_one(db, settings):
    with db.connect() as c:
        part = c.execute("""SELECT p.*,j.output_ref FROM studio_generation_segments p JOIN shared_jobs j ON j.id=p.job AND j.owner=p.owner AND j.workspace=p.workspace
                           WHERE p.audio_asset IS NULL AND p.storage_error IS NULL AND j.status='completed' AND j.output_ref IS NOT NULL
                           ORDER BY p.generation,p.ordinal LIMIT 1""").fetchone()
    if part:
        try:
            with db.connect() as c:
                checked_parts(c, owned_generation(c, part["owner"], part["generation"]))
            result = import_recording(
                db,
                settings,
                part["owner"],
                part["workspace"],
                "provider",
                part["output_ref"],
            )
        except (HTTPException, OSError, ValueError):
            with db.connect(write=True) as c:
                c.execute(
                    "UPDATE studio_generation_segments SET storage_error='validated_output_import_failed' WHERE generation=? AND ordinal=? AND audio_asset IS NULL",
                    (part["generation"], part["ordinal"]),
                )
        else:
            with db.connect(write=True) as c:
                c.execute(
                    "UPDATE studio_generation_segments SET audio_asset=?,storage_error=NULL WHERE generation=? AND ordinal=? AND audio_asset IS NULL",
                    (result["id"], part["generation"], part["ordinal"]),
                )
        return True
    with db.connect() as c:
        generation = c.execute("""SELECT * FROM studio_generations g WHERE assembled_asset IS NULL AND assembly_error IS NULL
                             AND EXISTS(SELECT 1 FROM studio_generation_segments p WHERE p.generation=g.id)
                             AND NOT EXISTS(SELECT 1 FROM studio_generation_segments p WHERE p.generation=g.id AND p.audio_asset IS NULL)
                             ORDER BY created,id LIMIT 1""").fetchone()
        if not generation:
            return False
        parts = c.execute(
            "SELECT * FROM studio_generation_segments WHERE generation=? ORDER BY ordinal",
            (generation["id"],),
        ).fetchall()
    try:
        with db.connect() as c:
            checked_parts(c, dict(generation))
        if len(parts) == 1:
            with db.connect() as c:
                row = owned(
                    c,
                    generation["owner"],
                    parts[0]["audio_asset"],
                    generation["workspace"],
                )
                verify_version(c, row)
                aid = row["id"]
        else:
            with tempfile.TemporaryDirectory(prefix="shruti-assembly-") as tmp:
                output = Path(tmp) / "narration.wav"
                join_wavs(db, settings, generation, parts, output)
                with output.open("rb") as source:
                    result = ingest(
                        db,
                        settings,
                        generation["owner"],
                        generation["workspace"],
                        source,
                        "Studio narration.wav",
                        source_type="provider_generated",
                        declared_source="ai_generated",
                        source_ref=generation["id"],
                        consent="Assembled from validated, authorized Sarvam generation segments.",
                    )
                aid = result["id"]
        with db.connect(write=True) as c:
            c.execute(
                "UPDATE studio_generations SET assembled_asset=? WHERE id=? AND assembled_asset IS NULL",
                (aid, generation["id"]),
            )
    except (HTTPException, OSError, ValueError, wave.Error, EOFError):
        with db.connect(write=True) as c:
            c.execute(
                "UPDATE studio_generations SET assembly_error='local_assembly_failed' WHERE id=? AND assembled_asset IS NULL",
                (generation["id"],),
            )
    return True
