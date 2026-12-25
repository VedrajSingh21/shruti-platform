"""Bounded, deterministic, local PCM speech-acoustics measurements.

No acoustic labels are inferred as ground truth. In particular, pause and breath
regions are low-energy or noise-like candidates, not confirmed speech events.
All output is relative to digital full scale (dBFS), not calibrated SPL.
"""

from __future__ import annotations

import math
import statistics
import struct
from array import array
from functools import lru_cache

VERSION = "acoustics-v1"
MAX_WAV_BYTES = 16 * 1024 * 1024
MAX_SECONDS = 60
MIN_RATE = 8000
MAX_RATE = 48000
ANALYSIS_RATE = 8000
FLOOR_DBFS = -120.0
MAX_WAVEFORM_POINTS = 320
MAX_SPECTROGRAM_COLUMNS = 120
MAX_TIMELINE_POINTS = 360
FFT_SIZE = 512
SPECTROGRAM_BANDS = 48


def _db(value: float) -> float:
    return round(max(FLOOR_DBFS, 20.0 * math.log10(max(value, 1e-6))), 2)


def _round_time(value: float) -> float:
    return round(value, 6)


def _pcm_chunks(raw: bytes) -> tuple[int, int, int, memoryview]:
    """Validate RIFF structure, PCM format and exact bounded frame count.

    Integer little-endian PCM format 1 is supported; compressed, IEEE float and
    extensible WAV variants require an explicit conversion by the owner.
    """
    if not isinstance(raw, bytes) or not 44 <= len(raw) <= MAX_WAV_BYTES:
        raise ValueError("WAV must be between 44 bytes and 16 MiB.")
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("Expected a little-endian RIFF/WAVE file.")
    declared_size = struct.unpack_from("<I", raw, 4)[0]
    if declared_size + 8 != len(raw):
        raise ValueError(
            "RIFF size does not match the file; truncated or trailing data."
        )
    fmt = None
    data = None
    cursor = 12
    while cursor < len(raw):
        if cursor + 8 > len(raw):
            raise ValueError("Incomplete WAV chunk header.")
        kind = raw[cursor : cursor + 4]
        size = struct.unpack_from("<I", raw, cursor + 4)[0]
        start = cursor + 8
        end = start + size
        if end > len(raw):
            raise ValueError("Truncated WAV chunk.")
        if kind == b"fmt ":
            if fmt is not None or size not in (16, 18):
                raise ValueError("Expected one standard integer PCM format chunk.")
            fmt = struct.unpack_from("<HHIIHH", raw, start)
            if size == 18 and struct.unpack_from("<H", raw, start + 16)[0] != 0:
                raise ValueError("Unsupported WAV format extension.")
        elif kind == b"data":
            if fmt is None or data is not None:
                raise ValueError(
                    "WAV must contain one format chunk followed by one data chunk."
                )
            data = memoryview(raw)[start:end]
        # Some PCM writers omit the optional pad at the physical end of
        # a file. Accept this only for the terminal data chunk, never for
        # interior odd chunks or an incomplete header.
        if size & 1 and end == len(raw) and kind == b"data":
            cursor = end
        else:
            cursor = end + (size & 1)
        if cursor > len(raw):
            raise ValueError("Missing WAV chunk padding.")
    if fmt is None or data is None:
        raise ValueError("WAV format or audio data is missing.")
    encoding, channels, rate, byte_rate, alignment, bits = fmt
    if encoding != 1 or bits not in (8, 16, 24, 32):
        raise ValueError("Only integer PCM WAV (8, 16, 24 or 32 bits) is supported.")
    if channels not in (1, 2):
        raise ValueError("Only mono or stereo PCM WAV is supported.")
    if not MIN_RATE <= rate <= MAX_RATE:
        raise ValueError("Sample rate must be between 8,000 and 48,000 Hz.")
    if alignment != channels * (bits // 8) or byte_rate != rate * alignment:
        raise ValueError("Inconsistent PCM frame alignment or byte rate.")
    if not data or len(data) % alignment:
        raise ValueError("PCM audio must contain complete, non-empty frames.")
    frames = len(data) // alignment
    if frames > rate * MAX_SECONDS:
        raise ValueError("Recording duration exceeds 60 seconds.")
    return rate, channels, bits, data


def _decode_pcm(data: memoryview, channels: int, bits: int) -> tuple[array, float]:
    """Decode native frames into a float mono mix and count clipped samples."""
    scale = float(1 << (bits - 1))
    near_clip = int(scale * 0.999)
    if bits in (8, 16, 32):
        code = {8: "B", 16: "h", 32: "i"}[bits]
        frames = struct.iter_unpack("<" + code * channels, data)
        if bits == 8:
            frames = (tuple(x - 128 for x in frame) for frame in frames)
    else:
        frame_bytes = channels * 3
        frames = (
            tuple(
                int.from_bytes(
                    data[pos + i * 3 : pos + (i + 1) * 3], "little", signed=True
                )
                for i in range(channels)
            )
            for pos in range(0, len(data), frame_bytes)
        )
    samples = array("f")
    clipped = 0
    if channels == 1:
        for (value,) in frames:
            samples.append(value / scale)
            clipped += abs(value) >= near_clip
    else:
        for left, right in frames:
            samples.append((left + right) / (2 * scale))
            clipped += (abs(left) >= near_clip) + (abs(right) >= near_clip)
    return samples, clipped / (len(samples) * channels)


def _resample(samples: array, source_rate: int) -> array:
    """Box-filter downsample for bounded 8 kHz analysis; not mastering quality."""
    if source_rate == ANALYSIS_RATE:
        return samples
    count = max(1, math.ceil(len(samples) * ANALYSIS_RATE / source_rate))
    result = array("f")
    for i in range(count):
        a = i * source_rate // ANALYSIS_RATE
        b = min(len(samples), (i + 1) * source_rate // ANALYSIS_RATE)
        if b > a:
            result.append(sum(samples[a:b]) / (b - a))
    return result


def _waveform(samples: array, rate: int) -> list[dict]:
    count = min(MAX_WAVEFORM_POINTS, len(samples))
    waveform = []
    for i in range(count):
        lo = i * len(samples) // count
        hi = (i + 1) * len(samples) // count
        part = samples[lo:hi]
        waveform.append(
            {
                "time": _round_time(lo / rate),
                "min": round(min(part), 5),
                "max": round(max(part), 5),
            }
        )
    return waveform


def _rms(values) -> float:
    return math.sqrt(sum(x * x for x in values) / len(values)) if len(values) else 0.0


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * fraction))
    return ordered[index]


def _frame_feature(samples: array, start: int, end: int) -> dict:
    part = samples[start:end]
    crossings = sum((a < 0) != (b < 0) for a, b in zip(part, part[1:]))
    return {
        "start": start / ANALYSIS_RATE,
        "end": end / ANALYSIS_RATE,
        "dbfs": _db(_rms(part)),
        "zcr": crossings / max(1, len(part) - 1),
    }


def _regions(frames: list[dict], flags: list[bool], minimum: float) -> list[dict]:
    regions = []
    active = None
    for index, present in enumerate([*flags, False]):
        if present:
            if active is None:
                active = index
        elif active is not None:
            start = frames[active]["start"]
            end = frames[index - 1]["end"]
            if end - start + 1e-9 >= minimum:
                regions.append(
                    {
                        "start": _round_time(start),
                        "end": _round_time(end),
                        "duration_seconds": _round_time(end - start),
                        "_first": active,
                        "_last": index,
                    }
                )
            active = None
    return regions


def _sample_indexes(total: int, cap: int) -> list[int]:
    if total <= cap:
        return list(range(total))
    return [round(i * (total - 1) / (cap - 1)) for i in range(cap)]


def _window(samples: array, center: int, length: int) -> list[float]:
    """Zero-pad only outside the recording at the boundary."""
    start = center - length // 2
    lo = max(0, start)
    hi = min(len(samples), start + length)
    return [0.0] * (lo - start) + list(samples[lo:hi]) + [0.0] * (start + length - hi)


@lru_cache(maxsize=1)
def _fft_plan() -> tuple[list[int], list[list[complex]], list[float]]:
    width = FFT_SIZE.bit_length() - 1
    reverse = [int(f"{i:0{width}b}"[::-1], 2) for i in range(FFT_SIZE)]
    twiddles = []
    n = 2
    while n <= FFT_SIZE:
        twiddles.append(
            [
                complex(math.cos(-2 * math.pi * j / n), math.sin(-2 * math.pi * j / n))
                for j in range(n // 2)
            ]
        )
        n *= 2
    hann = [
        0.5 - 0.5 * math.cos(2 * math.pi * i / (FFT_SIZE - 1)) for i in range(FFT_SIZE)
    ]
    return reverse, twiddles, hann


def _fft(values: list[complex]) -> list[complex]:
    reverse, twiddles, _ = _fft_plan()
    output = [values[i] for i in reverse]
    size = 2
    for level in twiddles:
        half = size // 2
        for begin in range(0, FFT_SIZE, size):
            for j, w in enumerate(level):
                a = begin + j
                b = a + half
                q = output[b] * w
                p = output[a]
                output[a] = p + q
                output[b] = p - q
        size *= 2
    return output


def _spectrogram(samples: array) -> dict:
    _, _, hann = _fft_plan()
    count = min(MAX_SPECTROGRAM_COLUMNS, max(1, math.ceil(len(samples) / 160)))
    centers = [
        min(len(samples) - 1, int((i + 0.5) * len(samples) / count))
        for i in range(count)
    ]
    bin_count = FFT_SIZE // 2 + 1
    bands = [
        (i * bin_count // SPECTROGRAM_BANDS, (i + 1) * bin_count // SPECTROGRAM_BANDS)
        for i in range(SPECTROGRAM_BANDS)
    ]
    frequencies = [
        round((lo + hi - 1) * ANALYSIS_RATE / (2 * FFT_SIZE), 2) for lo, hi in bands
    ]
    rows = []
    # Normalize using the Hann coherent gain. A full-scale bin-centered
    # sinusoid is approximately 0 dBFS amplitude at its strongest bin.
    norm = sum(hann) / 2
    for center in centers:
        part = _window(samples, center, FFT_SIZE)
        spectrum = _fft([complex(v * w) for v, w in zip(part, hann)])
        amplitudes = [
            abs(v) / (norm * 2 if i in (0, bin_count - 1) else norm)
            for i, v in enumerate(spectrum[:bin_count])
        ]
        rows.append([_db(max(amplitudes[lo:hi])) for lo, hi in bands])
    return {
        "times": [_round_time(x / ANALYSIS_RATE) for x in centers],
        "frequencies_hz": frequencies,
        "values_db": rows,
    }


def _pitch_value(samples: array, center: int, threshold: float) -> float | None:
    size = 400  # 50 ms at 8 kHz, at least 3 cycles of a 65 Hz voice
    if len(samples) < size or center < size // 2 or center + size // 2 > len(samples):
        return None
    part = _window(samples, center, size)
    if _db(_rms(part)) <= threshold:
        return None
    mean = sum(part) / size
    part = [v - mean for v in part]
    if _rms(part) < 0.001:
        return None
    # Bounded normalized autocorrelation. The earliest strong local maximum
    # helps avoid selecting a subharmonic of a clearly periodic input.
    min_lag = math.ceil(ANALYSIS_RATE / 500)
    max_lag = ANALYSIS_RATE // 65
    squared = [0.0]
    for v in part:
        squared.append(squared[-1] + v * v)
    scores = []
    for lag in range(min_lag - 1, max_lag + 2):
        denominator = math.sqrt(squared[size - lag] * (squared[-1] - squared[lag]))
        scores.append(
            sum(a * b for a, b in zip(part[:-lag], part[lag:])) / denominator
            if denominator > 1e-12
            else 0.0
        )
    peaks = [
        i
        for i in range(1, len(scores) - 1)
        if scores[i] >= scores[i - 1] and scores[i] > scores[i + 1]
    ]
    if not peaks:
        return None
    best = max(scores[i] for i in peaks)
    if best < 0.65:
        return None
    i = next(i for i in peaks if scores[i] >= max(0.65, best * 0.9))
    a, b, c = scores[i - 1], scores[i], scores[i + 1]
    curvature = a - 2 * b + c
    correction = (
        max(-0.5, min(0.5, 0.5 * (a - c) / curvature)) if abs(curvature) > 1e-9 else 0
    )
    hz = ANALYSIS_RATE / (min_lag - 1 + i + correction)
    return round(hz, 2) if 65 <= hz <= 500 else None


def _noise_like(samples: array, frame: dict) -> bool:
    start = round(frame["start"] * ANALYSIS_RATE)
    end = round(frame["end"] * ANALYSIS_RATE)
    part = samples[start:end]
    if len(part) < 80:
        return False
    # Reject periodic quiet sounds. Weakly correlated high-crossing frames
    # are merely noise-like; fricatives, room noise and mic artifacts can also
    # pass this test, so every candidate is unverified.
    mean = sum(part) / len(part)
    centered = [v - mean for v in part]
    energy = sum(v * v for v in centered)
    if energy <= 1e-12:
        return False
    return all(
        abs(sum(a * b for a, b in zip(centered[:-lag], centered[lag:]))) / energy < 0.55
        for lag in range(2, min(25, len(centered) // 2))
    )


def analyze_wav(raw: bytes) -> dict:
    """Validate a local PCM WAV and return a finite, compact JSON report."""
    rate, channels, bits, data = _pcm_chunks(raw)
    native, clipping_ratio = _decode_pcm(data, channels, bits)
    duration = len(native) / rate
    samples = _resample(native, rate)
    waveform = _waveform(native, rate)

    frame_length = ANALYSIS_RATE // 50  # non-overlapping 20 ms frames
    features = [
        _frame_feature(samples, i, min(i + frame_length, len(samples)))
        for i in range(0, len(samples), frame_length)
    ]
    features[-1]["end"] = min(features[-1]["end"], duration)
    intensity = [f["dbfs"] for f in features]
    # Estimate silence from an adaptive, bounded relative intensity threshold.
    # This remains a low-energy measurement, not speech activity ground truth.
    threshold = round(max(-65.0, min(-40.0, _percentile(intensity, 0.8) - 28.0)), 2)
    quiet = [f["dbfs"] <= threshold for f in features]
    pauses = _regions(features, quiet, minimum=0.10)
    quiet_seconds = sum(
        f["end"] - f["start"] for f, is_quiet in zip(features, quiet) if is_quiet
    )
    analysis_duration = duration
    silence_ratio = min(1.0, quiet_seconds / analysis_duration)

    strong = [x for x in intensity if x > threshold]
    typical = _percentile(strong, 0.75) if strong else threshold
    breath_upper = typical - 8.0
    noise_flags = [
        threshold + 3.0 < frame["dbfs"] <= breath_upper
        and frame["zcr"] >= 0.13
        and _noise_like(samples, frame)
        for frame in features
    ]
    candidate_regions = _regions(features, noise_flags, minimum=0.08)
    breath_candidates = []
    for region in candidate_regions:
        first, last = region["_first"], region["_last"]
        duration_seconds = region["duration_seconds"]
        if duration_seconds > 0.8 or not strong:
            continue
        # Require louder neighboring activity within 500 ms, otherwise a
        # stationary noise-only recording can be falsely labeled as a breath.
        nearby = (
            features[max(0, first - 25) : first]
            + features[last : min(len(features), last + 25)]
        )
        if not any(f["dbfs"] >= typical - 3 for f in nearby):
            continue
        breath_candidates.append(
            {
                "start": region["start"],
                "end": region["end"],
                "duration_seconds": duration_seconds,
                "mean_dbfs": round(
                    statistics.mean(f["dbfs"] for f in features[first:last]), 2
                ),
                "verification": "unverified",
            }
        )

    energy = [
        {
            "time": _round_time((features[i]["start"] + features[i]["end"]) / 2),
            "dbfs": features[i]["dbfs"],
        }
        for i in _sample_indexes(len(features), MAX_TIMELINE_POINTS)
    ]
    pitch = []
    pitch_count = min(MAX_TIMELINE_POINTS, max(1, math.ceil(duration / 0.10)))
    for i in range(pitch_count):
        center = min(len(samples) - 1, int((i + 0.5) * len(samples) / pitch_count))
        hz = _pitch_value(samples, center, threshold)
        pitch.append({"time": _round_time(center / ANALYSIS_RATE), "hz": hz})
    pitches = [p["hz"] for p in pitch if p["hz"] is not None]
    for region in pauses:
        region.pop("_first")
        region.pop("_last")

    warnings = [
        "Pause and speech-like ratios are energy-based estimates, not linguistic or voice-activity labels.",
        "Candidate breath regions are heuristic, unverified noise-like events; inspect and annotate manually. No breath detection accuracy is claimed.",
        "Pitch estimates report periodicity only; non-speech tones may appear voiced.",
        "Intensity is relative digital dBFS, not calibrated sound-pressure level.",
        "Analysis uses a bounded 8 kHz mono mix; spectral detail above 4 kHz is not measured.",
    ]
    if channels == 2:
        warnings.append(
            "Stereo channels were averaged for analysis; out-of-phase signals can cancel."
        )
    if not pitches:
        warnings.append(
            "No sufficiently periodic pitch frames were observed; pitch metrics remain null."
        )
    if duration < 0.1:
        warnings.append("Very short recording; temporal observations are limited.")

    return {
        "version": VERSION,
        "duration_seconds": _round_time(duration),
        "sample_rate": rate,
        "channels": channels,
        "bits_per_sample": bits,
        "analysis_sample_rate": ANALYSIS_RATE,
        "settings": {
            "silence_threshold_dbfs": threshold,
            "energy_frame_ms": 20,
            "minimum_pause_seconds": 0.1,
            "pitch_search_hz": [65, 500],
            "breath_candidate_duration_seconds": [0.08, 0.8],
            "spectrogram_fft_size": FFT_SIZE,
            "spectrogram_window_ms": 64,
            "clipping_abs_threshold": 0.999,
        },
        "metrics": {
            "rms_dbfs": _db(_rms(native)),
            "peak_dbfs": _db(max(abs(v) for v in native)),
            "clipping_ratio": round(clipping_ratio, 6),
            "silence_ratio": round(silence_ratio, 6),
            "speech_like_ratio": round(1.0 - silence_ratio, 6),
            "pause_count": len(pauses),
            "mean_pause_seconds": round(
                statistics.mean(p["duration_seconds"] for p in pauses), 4
            )
            if pauses
            else None,
            "median_pitch_hz": round(statistics.median(pitches), 2)
            if pitches
            else None,
            "pitch_min_hz": min(pitches) if pitches else None,
            "pitch_max_hz": max(pitches) if pitches else None,
            "intensity_range_db": round(max(strong) - min(strong), 2)
            if strong
            else None,
            "candidate_breath_count": len(breath_candidates),
            "mean_candidate_breath_seconds": round(
                statistics.mean(p["duration_seconds"] for p in breath_candidates), 4
            )
            if breath_candidates
            else None,
        },
        "waveform": waveform,
        "spectrogram": _spectrogram(samples),
        "energy": energy,
        "pitch": pitch,
        "pauses": pauses,
        "breath_candidates": breath_candidates,
        "warnings": warnings,
    }
