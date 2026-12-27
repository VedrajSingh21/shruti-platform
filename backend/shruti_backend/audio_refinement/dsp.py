"""Bounded, real PCM operations. FFmpeg decodes/resamples and pitch-preserving atempo.
NumPy applies sample-accurate mathematical transforms to actual selected frames.
"""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import HTTPException
from scipy.signal import windows

from ..audio_library import media

ALGORITHM = "refinement-pcm-v1-ffmpeg-atempo-loudnorm"
MAX_SECONDS = 180
MAX_PCM_BYTES = MAX_SECONDS * 48000 * 2 * 2 + 4096


def max_frames(settings, rate, channels):
    return (
        min(
            MAX_SECONDS,
            settings.audio_max_seconds,
            (settings.audio_upload_mib * 1024 * 1024 - 4096) / (rate * channels * 2),
        )
        * rate
    )


def bounded(data, settings, rate, channels):
    if len(data) <= 0:
        raise HTTPException(422, "An edit cannot produce an empty recording.")
    if len(data) > max_frames(settings, rate, channels):
        raise HTTPException(
            413, "Edited audio exceeds the 180-second or storage limit."
        )
    return data


def decode_pcm(settings, original: Path, out: Path, rate: int, channels: int):
    if not media.DECODE_SLOTS.acquire(False):
        raise HTTPException(429, "Media decoder busy. Retry shortly.")
    try:
        info = media.probe(settings, original)
        media.run(
            [
                settings.ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-max_alloc",
                "67108864",
                *media.options(),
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
                str(min(MAX_SECONDS, settings.audio_max_seconds) + 1),
                "-ar",
                str(rate),
                "-ac",
                str(channels),
                "-c:a",
                "pcm_s16le",
                "-map_metadata",
                "-1",
                "-f",
                "wav",
                "-y",
                str(out),
            ],
            60,
            stdout=subprocess.DEVNULL,
        )
        return bounded(read_pcm(out, rate, channels), settings, rate, channels)
    finally:
        media.DECODE_SLOTS.release()


def read_pcm(path, rate, channels):
    try:
        if path.stat().st_size > MAX_PCM_BYTES * 2:
            raise HTTPException(413, "PCM recording exceeds the bounded edit buffer.")
        with wave.open(str(path), "rb") as f:
            if (
                f.getframerate() != rate
                or f.getnchannels() != channels
                or f.getsampwidth() != 2
            ):
                raise ValueError()
            n = f.getnframes()
            samples = np.frombuffer(f.readframes(n), dtype="<i2").astype(np.float32)
            if len(samples) != n * channels:
                raise ValueError()
            return samples.reshape(-1, channels) / np.float32(32768)
    except (wave.Error, EOFError, ValueError, OSError):
        raise HTTPException(422, "Decoded PCM data is invalid.") from None


def write_pcm(path, data, rate):
    samples = np.clip(np.rint(data * 32768), -32768, 32767).astype("<i2")
    sf.write(str(path), samples, rate, format="WAV", subtype="PCM_16")


def frame(ms, rate):
    return round(ms * rate / 1000)


def rms_db(data):
    return 20 * math.log10(
        max(1e-12, float(np.sqrt(np.mean(np.square(data, dtype=np.float64)))))
    )


def measurements(data):
    """Measured decoded output PCM metrics; dBFS is not LUFS."""
    peak = float(np.max(np.abs(data)))
    return {
        "frames": len(data),
        "rms_dbfs": round(rms_db(data), 3) if np.any(data) else None,
        "peak_dbfs": round(20 * math.log10(peak), 3) if peak > 0 else None,
        "full_scale_samples": int(
            np.count_nonzero((data >= 32767 / 32768) | (data <= -1))
        ),
    }


def boundary_blend(original, changed, n):
    # Crossfade only inside the replacement. Outside selection is byte-equivalent
    # to the decoded input; no overlap shortens the intended replacement duration.
    n = min(n, len(original) // 2, len(changed) // 2)
    if n < 2:
        return changed
    changed = changed.copy()
    ramp = windows.hann(2 * n, sym=True)[:n].astype(np.float32)
    w = (ramp / ramp[-1])[:, None]
    changed[:n] = original[:n] * (1 - w) + changed[:n] * w
    changed[-n:] = changed[-n:] * (1 - w) + original[-n:] * w
    return changed


def filter_pcm(settings, data, rate, channels, directory, filt):
    source = directory / "filter-in.wav"
    out = directory / "filter-out.wav"
    write_pcm(source, data, rate)
    media.run(
        [
            settings.ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "2",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(source),
            "-af",
            filt,
            "-t",
            str(MAX_SECONDS + 1),
            "-ar",
            str(rate),
            "-ac",
            str(channels),
            "-c:a",
            "pcm_s16le",
            "-map_metadata",
            "-1",
            "-f",
            "wav",
            "-y",
            str(out),
        ],
        60,
        stdout=subprocess.DEVNULL,
    )
    return bounded(read_pcm(out, rate, channels), settings, rate, channels)


def tempo(settings, data, rate, channels, directory, factor):
    if factor < 0.5 or factor > 2:
        raise HTTPException(422, "Time-stretch ratio must be between 0.5 and 2.")
    if len(data) < frame(100, rate):
        raise HTTPException(422, "Select at least 100 ms for time stretching.")
    desired = round(len(data) / factor)
    if desired > max_frames(settings, rate, channels):
        raise HTTPException(413, "Stretched selection exceeds the edit limit.")
    # atempo preserves pitch rather than changing sample rate. FFmpeg determines
    # actual frame length; never append fabricated samples to claim exact duration.
    return filter_pcm(settings, data, rate, channels, directory, f"atempo={factor:.9f}")


def apply(settings, request, data, rate, directory, secondary=None):
    op = request.operation
    channels = data.shape[1]
    n = len(data)
    s = frame(request.start_ms, rate)
    e = frame(request.end_ms, rate) if request.end_ms is not None else n
    # Stored duration is rounded to nearest ms; permit one rounding interval only.
    if e > n and e - n <= max(1, math.ceil(rate / 1000)):
        e = n
    if s > n or e > n:
        raise HTTPException(422, "Selection lies outside the actual recording.")
    point = op in ("split", "insert_silence")
    whole = op in ("join", "speed", "loudness_normalize")
    if not point and not whole and (s >= e):
        raise HTTPException(422, "Select a non-empty region.")
    if whole and (s != 0 or e != n):
        raise HTTPException(422, "This operation applies to the whole recording.")
    blend = frame(request.crossfade_ms, rate)
    p = request.parameter
    details = {
        "start_frame": s,
        "end_frame": e,
        "input_frames": n,
        "sample_rate": rate,
        "channels": channels,
        "crossfade_frames_requested": blend,
        "operation": op,
    }
    if op == "trim":
        outputs = [data[s:e]]
    elif op == "split":
        if not 0 < s < n:
            raise HTTPException(422, "Split point must be inside the recording.")
        details["end_frame"] = s
        outputs = [data[:s], data[s:]]
    elif op == "join":
        overlap = min(blend, n - 1, len(secondary) - 1)
        if overlap < 0:
            raise HTTPException(422, "Cannot join empty recordings.")
        if n + len(secondary) - overlap > max_frames(settings, rate, channels):
            raise HTTPException(413, "Joined output exceeds the edit limit.")
        if overlap:
            w = np.linspace(0, 1, overlap, dtype=np.float32)[:, None]
            outputs = [
                np.concatenate(
                    (
                        data[:-overlap],
                        data[-overlap:] * (1 - w) + secondary[:overlap] * w,
                        secondary[overlap:],
                    )
                )
            ]
        else:
            outputs = [np.concatenate((data, secondary))]
        details["actual_overlap_frames"] = overlap
    elif op == "insert_silence":
        padding = frame(p, rate)
        if n + padding > max_frames(settings, rate, channels):
            raise HTTPException(413, "Silence insertion exceeds the edit limit.")
        details["end_frame"] = s
        outputs = [
            np.concatenate(
                (data[:s], np.zeros((padding, channels), dtype=np.float32), data[s:])
            )
        ]
    elif op == "speed":
        outputs = [tempo(settings, data, rate, channels, directory, p)]
    elif op == "loudness_normalize":
        if rms_db(data) < -100:
            raise HTTPException(
                422, "Silent audio has no meaningful loudness to normalize."
            )
        outputs = [
            filter_pcm(
                settings,
                data,
                rate,
                channels,
                directory,
                f"loudnorm=I={p:.4f}:TP=-1.5:LRA=7",
            )
        ]
        details["target_lufs"] = p
        details["true_peak_target_dbtp"] = -1.5
    else:
        region = data[s:e]
        details["selected_rms_dbfs"] = round(rms_db(region), 3)
        if op in ("gain", "breath_gain"):
            scaled = region * np.float32(10 ** (p / 20))
            details["samples_over_full_scale"] = int(
                np.count_nonzero(np.abs(scaled) > 1)
            )
            changed = boundary_blend(region, scaled, blend)
        elif op in ("fade_in", "fade_out"):
            w = np.linspace(0, 1, len(region), dtype=np.float32)[:, None]
            changed = region * (w if op == "fade_in" else 1 - w)
        elif op in ("shorten_silence", "extend_pause"):
            if rms_db(region) > -35 or float(np.max(np.abs(region))) > 10 ** (-18 / 20):
                raise HTTPException(
                    422,
                    "This region is not sufficiently quiet for a pause/silence operation; choose a quiet region.",
                )
            if op == "shorten_silence":
                want = frame(p, rate)
                if want >= len(region):
                    raise HTTPException(
                        422, "Requested silence is not shorter than the selection."
                    )
                left = want // 2
                right = want - left
                changed = (
                    np.concatenate((region[:left], region[len(region) - right :]))
                    if want
                    else region[:0]
                )
            else:
                want = frame(p, rate)
                if n + want > max_frames(settings, rate, channels):
                    raise HTTPException(413, "Extended pause exceeds the edit limit.")
                mid = len(region) // 2
                changed = np.concatenate(
                    (
                        region[:mid],
                        np.zeros((want, channels), dtype=np.float32),
                        region[mid:],
                    )
                )
        elif op in ("time_stretch", "breath_duration"):
            factor = p if op == "time_stretch" else len(region) / frame(p, rate)
            changed = boundary_blend(
                region,
                tempo(settings, region, rate, channels, directory, factor),
                blend,
            )
        elif op == "replace_region":
            changed = boundary_blend(region, secondary, blend)
        else:
            raise HTTPException(422, "Unsupported operation.")
        if n - len(region) + len(changed) > max_frames(settings, rate, channels):
            raise HTTPException(413, "Edited output exceeds the edit limit.")
        details["replacement_frames"] = len(changed)
        outputs = [np.concatenate((data[:s], changed, data[e:]))]
    for result in outputs:
        bounded(result, settings, rate, channels)
    details["output_frames"] = [len(result) for result in outputs]
    return outputs, details
