"""Bounded, genuine FFprobe/FFmpeg processing of local opaque upload files."""

from __future__ import annotations

import array
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import wave

from fastapi import HTTPException

CHUNK = 256 * 1024
FORMAT_WHITELIST = "wav,mp3,flac,aac,mov,ogg,matroska,webm"
DECODE_SLOTS = threading.BoundedSemaphore(2)
SAMPLE_RATE = 16000


def available(settings):
    return bool(shutil.which(settings.ffmpeg) and shutil.which(settings.ffprobe))


def file_hash(path):
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        while data := f.read(CHUNK):
            n += len(data)
            h.update(data)
    return n, h.hexdigest()


def spool(source, path, limit):
    h = hashlib.sha256()
    n = 0
    with open(path, "wb") as out:
        while data := source.read(CHUNK):
            n += len(data)
            if n > limit:
                raise HTTPException(413, "Audio exceeds the configured upload limit.")
            h.update(data)
            out.write(data)
    if not n:
        raise HTTPException(422, "Media file is empty.")
    return n, h.hexdigest()


def run(command, timeout, *, stdout=subprocess.PIPE):
    # No shell, inherited provider environment, external URLs or raw stderr returned.
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "LANG", "LC_ALL"}
    }
    try:
        return subprocess.run(
            command,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            check=True,
            env=env,
        )
    except FileNotFoundError:
        raise HTTPException(
            503, "FFmpeg and FFprobe must be installed on the backend computer."
        ) from None
    except subprocess.TimeoutExpired:
        raise HTTPException(422, "Media processing exceeded the time limit.") from None
    except subprocess.CalledProcessError:
        raise HTTPException(
            422, "Media decoding failed or format is unsupported."
        ) from None


def options():
    return [
        "-protocol_whitelist",
        "file,pipe",
        "-format_whitelist",
        FORMAT_WHITELIST,
        "-probesize",
        "5000000",
        "-analyzeduration",
        "5000000",
        "-max_streams",
        "16",
    ]


def number(value, cast):
    try:
        n = cast(value)
        return n if math.isfinite(n) and n > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def probe(settings, path):
    command = [
        settings.ffprobe,
        "-v",
        "error",
        "-max_alloc",
        "67108864",
        *options(),
        "-show_entries",
        "format=format_name,duration,bit_rate:stream=index,codec_type,codec_name,sample_rate,channels,bit_rate,duration",
        "-of",
        "json",
        str(path),
    ]
    response = run(command, 30).stdout
    if len(response) > 100_000:
        raise HTTPException(422, "Invalid media metadata.")
    try:
        value = json.loads(response)
        streams = value["streams"]
        fmt = value["format"]
        audio = next(s for s in streams if s.get("codec_type") == "audio")
        names = set(fmt["format_name"].split(","))
        codec = audio["codec_name"]
        rate, channels = int(audio["sample_rate"]), int(audio["channels"])
        if not 8000 <= rate <= 192000 or not 1 <= channels <= 8:
            raise ValueError()
        # Actual container and stream metadata, not the original filename.
        video = any(s.get("codec_type") == "video" for s in streams)
        if "wav" in names:
            mime, ext = "audio/wav", "wav"
        elif "mp3" in names:
            mime, ext = "audio/mpeg", "mp3"
        elif "flac" in names:
            mime, ext = "audio/flac", "flac"
        elif "aac" in names:
            mime, ext = "audio/aac", "aac"
        elif "ogg" in names and not video:
            mime, ext = "audio/ogg", "ogg"
        elif "webm" in names or "matroska" in names:
            with open(path, "rb") as f:
                head = f.read(4096)
            if b"webm" not in head or b"matroska" in head:
                raise ValueError()
            mime, ext = ("video/webm", "webm") if video else ("audio/webm", "webm")
        elif "mov" in names:
            # MOV/MP4 share a demuxer; a QuickTime ftyp brand is verified from bytes.
            with open(path, "rb") as f:
                head = f.read(16)
            quicktime = head[4:8] == b"ftyp" and head[8:12] == b"qt  "
            mime, ext = (
                (("video/quicktime", "mov") if quicktime else ("video/mp4", "mp4"))
                if video
                else ("audio/mp4", "m4a")
            )
        else:
            raise ValueError()
        duration = number(audio.get("duration"), float) or number(
            fmt.get("duration"), float
        )
        if duration and duration > settings.audio_max_seconds + 0.1:
            raise HTTPException(413, "Audio exceeds the configured duration limit.")
        bitrate = number(audio.get("bit_rate"), int) or (
            None if video else number(fmt.get("bit_rate"), int)
        )
        return {
            "mime": mime,
            "ext": ext,
            "codec": str(codec)[:64],
            "sample_rate": rate,
            "channels": channels,
            "bitrate": bitrate,
            "stream_index": int(audio["index"]),
        }
    except (
        KeyError,
        StopIteration,
        ValueError,
        TypeError,
        UnicodeError,
        AttributeError,
    ):
        raise HTTPException(422, "No compatible audio stream was detected.") from None


def waveform(path):
    with wave.open(str(path), "rb") as f:
        if (
            f.getframerate() != SAMPLE_RATE
            or f.getnchannels() != 1
            or f.getsampwidth() != 2
        ):
            raise HTTPException(422, "Analysis copy is not standardized PCM.")
        frames = f.getnframes()
        if not frames:
            raise HTTPException(422, "Decoded media has no audio samples.")
        # Equal fixed-size bins, bounded memory and actual minimum/maximum samples.
        width = max(1, math.ceil(frames / 512))
        peaks = []
        total = 0
        while raw := f.readframes(width):
            a = array.array("h")
            a.frombytes(raw)
            if sys.byteorder != "little":
                a.byteswap()
            total += len(a)
            peaks.append(
                {"min": round(min(a) / 32768, 5), "max": round(max(a) / 32768, 5)}
            )
        if total != frames:
            raise HTTPException(422, "Decoded audio is truncated.")
        return max(1, round(frames / SAMPLE_RATE * 1000)), peaks


def decode(settings, original, analysis):
    if not available(settings):
        raise HTTPException(503, "Install FFmpeg and FFprobe on the backend computer.")
    if not DECODE_SLOTS.acquire(False):
        raise HTTPException(429, "Media processor busy. Try again shortly.")
    try:
        info = probe(settings, original)
        command = [
            settings.ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-max_alloc",
            "67108864",
            *options(),
            "-threads",
            "2",
            "-i",
            str(original),
            "-map",
            f"0:{info['stream_index']}",
            "-vn",
            "-sn",
            "-dn",
            "-t",
            str(settings.audio_max_seconds + 1),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            "-map_metadata",
            "-1",
            "-f",
            "wav",
            "-y",
            str(analysis),
        ]
        run(
            command,
            min(180, max(30, settings.audio_max_seconds // 4)),
            stdout=subprocess.DEVNULL,
        )
        duration, peaks = waveform(analysis)
        if duration > settings.audio_max_seconds * 1000:
            raise HTTPException(413, "Audio exceeds the configured duration limit.")
        # Analysis duration is measured from decoded samples, not unreliable container hints.
        return {**info, "duration_ms": duration, "waveform": peaks}
    except (wave.Error, EOFError, ValueError, OSError):
        raise HTTPException(422, "Invalid decoded media.") from None
    finally:
        DECODE_SLOTS.release()


def trim(settings, original, dest, start_ms, end_ms):
    if not DECODE_SLOTS.acquire(False):
        raise HTTPException(429, "Media processor busy. Try again shortly.")
    try:
        info = probe(settings, original)
        rate = min(info["sample_rate"], 48000)
        channels = min(info["channels"], 2)
        if (
            end_ms - start_ms
        ) * rate * channels * 2 / 1000 + 1024 > settings.audio_upload_mib * 1024 * 1024:
            raise HTTPException(
                413,
                "Trim derivative exceeds the configured storage limit; select a shorter interval.",
            )
        # PCM derivative at original rate/channel count (up to 2 for compatibility);
        # the original is never changed. A new analysis copy will be generated.
        run(
            [
                settings.ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                *options(),
                "-threads",
                "2",
                "-i",
                str(original),
                "-ss",
                str(start_ms / 1000),
                "-t",
                str((end_ms - start_ms) / 1000),
                "-map",
                f"0:{info['stream_index']}",
                "-vn",
                "-sn",
                "-dn",
                "-c:a",
                "pcm_s16le",
                "-ac",
                str(min(info["channels"], 2)),
                "-ar",
                str(min(info["sample_rate"], 48000)),
                "-map_metadata",
                "-1",
                "-f",
                "wav",
                "-y",
                str(dest),
            ],
            60,
            stdout=subprocess.DEVNULL,
        )
    finally:
        DECODE_SLOTS.release()
