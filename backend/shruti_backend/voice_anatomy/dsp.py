"""Measured features only. Pitch / breathing are conservative acoustic candidates."""

from __future__ import annotations

import itertools
import math
import os
import re
import subprocess
import tempfile
import threading
import wave

import numpy as np
from fastapi import HTTPException
from scipy import fft, signal

from ..audio_library.media import options, probe

VERSION = "voice-anatomy-dsp-2"
FS = 16000
MAX_COLUMNS = 700
MAX_PITCH = 2400
MAX_WAVEFORM = 2400
CLIP_THRESHOLD = 32767 / 32768


def rounded(v, places=3):
    return round(float(v), places) if np.isfinite(v) else None


def dbfs(amplitude):
    if not np.isfinite(amplitude) or amplitude <= 0:
        return None
    return rounded(20 * np.log10(amplitude))


def read_pcm(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, FS):
            raise HTTPException(409, "Stored analysis audio has unexpected format.")
        count = wav.getnframes()
        if not 0 < count <= FS * 3601:
            raise HTTPException(413, "Unsupported analysis duration.")
        raw = wav.readframes(count)
        if len(raw) != count * 2:
            raise HTTPException(409, "Stored analysis audio was truncated.")
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768


def native_metrics(settings, original, duration_ms):
    """Native decoded samples across all channels; sample clipping is a candidate, not proof."""
    info = probe(settings, original)
    max_scalars = 250_000_000
    # Always calculate EBU R128 on the original decoded stream. Large native streams
    # are measured with ebur128 only; the bounded canonical copy supplies sample metrics.
    maximum_seconds = min(settings.audio_max_seconds + 1, duration_ms / 1000 + 1)
    native_ok = info["sample_rate"] * info["channels"] * maximum_seconds <= max_scalars
    args = [
        settings.ffmpeg,
        "-nostdin",
        "-v",
        "info",
        "-nostats",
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
        str(maximum_seconds),
        "-af",
        "ebur128=peak=true:framelog=verbose",
    ]
    # Actual samples at source rate and channel count, not a stereo downmix.
    args += (
        ["-c:a", "pcm_f32le", "-f", "f32le", "pipe:1"]
        if native_ok
        else ["-f", "null", "-"]
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "LANG", "LC_ALL"}
    }
    timeout = min(180, max(30, settings.audio_max_seconds // 3))
    with tempfile.TemporaryFile() as stderr:
        try:
            proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE if native_ok else subprocess.DEVNULL,
                stderr=stderr,
                stdin=subprocess.DEVNULL,
                env=env,
            )
        except FileNotFoundError:
            raise HTTPException(
                503, "FFmpeg is required for EBU loudness measurements."
            ) from None
        timer = threading.Timer(timeout, proc.kill)
        timer.daemon = True
        timer.start()
        count = clipped = 0
        square = 0.0
        peak = 0.0
        try:
            if native_ok:
                assert proc.stdout is not None
                with proc.stdout as stream:
                    remainder = b""
                    while chunk := stream.read(256 * 1024):
                        chunk = remainder + chunk
                        tail = len(chunk) % 4
                        remainder = chunk[-tail:] if tail else b""
                        values = np.frombuffer(
                            chunk[:-tail] if tail else chunk, dtype="<f4"
                        )
                        if not np.all(np.isfinite(values)):
                            proc.kill()
                            raise HTTPException(
                                422, "Nonfinite decoded media is unsupported."
                            )
                        count += len(values)
                        if count > max_scalars:
                            proc.kill()
                            raise HTTPException(
                                413,
                                "Native analysis exceeds the configured processing limit.",
                            )
                        if len(values):
                            peak = max(peak, float(np.max(np.abs(values))))
                            square += float(
                                np.dot(
                                    values.astype(np.float64), values.astype(np.float64)
                                )
                            )
                            clipped += int(
                                np.count_nonzero(np.abs(values) >= CLIP_THRESHOLD)
                            )
            if proc.wait() != 0:
                raise HTTPException(
                    422, "Native audio loudness/decode failed or timed out."
                )
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        stderr.seek(0, 2)
        n = stderr.tell()
        stderr.seek(max(0, n - 16384))
        log = stderr.read().decode("utf-8", "replace")
    # The last summary has explicit BT.1770 integrated loudness and true peak.
    # EBU's -70 LUFS display value with no eligible blocks is not an actual estimate.
    block = log.rsplit("Summary:", 1)[-1]
    i = re.search(r"\bI:\s+(-?\d+(?:\.\d+)?)\s+LUFS", block)
    lra = re.search(r"\bLRA:\s+(-?\d+(?:\.\d+)?)\s+LU", block)
    tp = re.search(r"\bPeak:\s+(-?\d+(?:\.\d+)?)\s+dBFS", block)
    integrated = float(i.group(1)) if i and float(i.group(1)) > -70 else None
    out = {
        "integrated_lufs": integrated,
        "loudness_range_lu": float(lra.group(1))
        if lra and integrated is not None
        else None,
        "true_peak_dbtp": float(tp.group(1)) if tp else None,
        "loudness_standard": "FFmpeg ebur128 (ITU-R BS.1770 / EBU R128; true peak enabled)",
        "sample_metrics_scope": "native decoded channels"
        if count
        else "16 kHz mono analysis representation",
    }
    if count:
        out.update(
            peak_dbfs=dbfs(peak),
            rms_dbfs=dbfs(np.sqrt(square / count)),
            clipping_sample_count=clipped,
            clipping_fraction=rounded(clipped / count, 8),
        )
    else:
        out["native_sample_metrics_warning"] = (
            "Native scalar budget exceeded; sample peak/clipping refers only to mono analysis copy."
        )
    return out


def waveform(samples):
    step = max(1, math.ceil(len(samples) / MAX_WAVEFORM))
    out = []
    for i in range(0, len(samples), step):
        part = samples[i : i + step]
        out.append(
            [round(i * 1000 / FS, 2), rounded(part.min(), 5), rounded(part.max(), 5)]
        )
    return out


def blocks(samples, centers, width):
    offsets = np.arange(width) - width // 2
    ids = centers[:, None] + offsets
    return np.where(
        (ids >= 0) & (ids < len(samples)), samples[np.clip(ids, 0, len(samples) - 1)], 0
    ).astype(np.float32)


def pitch_track(samples, stride):
    # Normalized autocorrelation; period candidate must be a local maximum with
    # minimum prominence and periodicity. First strong maximum avoids octave errors.
    centers = np.arange(0, len(samples), stride)
    minlag, maxlag = int(FS / 500), int(FS / 60)
    width = 800
    pitch = []
    confidence = []
    for offset in range(0, len(centers), 96):
        batch = blocks(samples, centers[offset : offset + 96], width)
        means = batch.mean(axis=1, keepdims=True)
        batch -= means
        spectrum = fft.rfft(batch, n=2048, axis=1)
        ac = fft.irfft(abs(spectrum) ** 2, n=2048, axis=1)
        # Unbiased lag-dependent normalization using actual segment energies.
        cs = np.cumsum(batch**2, axis=1, dtype=np.float64)
        cs = np.pad(cs, ((0, 0), (1, 0)))
        lag = np.arange(minlag, maxlag + 1)
        denom = np.sqrt(np.maximum(0, cs[:, width - lag] * (cs[:, -1:] - cs[:, lag])))
        corr = np.divide(
            ac[:, lag], denom, out=np.zeros(denom.shape), where=denom > 1e-12
        )
        for row, value in zip(batch, corr, strict=True):
            if np.sqrt(np.mean(row**2)) < 0.003:
                pitch.append(None)
                confidence.append(None)
                continue
            peaks, _ = signal.find_peaks(value, prominence=0.08)
            if not len(peaks):
                pitch.append(None)
                confidence.append(None)
                continue
            strongest = float(value[peaks].max())
            eligible = [k for k in peaks if value[k] >= max(0.72, strongest * 0.9)]
            if not eligible:
                pitch.append(None)
                confidence.append(None)
                continue
            k = int(eligible[0])
            x = float(lag[k])
            c = float(value[k])
            if 0 < k < len(value) - 1:
                a, b, d = value[k - 1 : k + 2]
                secondary = float(a - 2 * b + d)
                if secondary < -1e-9:
                    x += float((a - d) / (2 * secondary))
            pitch.append(rounded(FS / x, 1))
            confidence.append(rounded(c, 3))
    return [
        {"time_ms": round(int(center) * 1000 / FS, 2), "hz": p, "periodicity": conf}
        for center, p, conf in zip(centers, pitch, confidence, strict=True)
    ]


def spectral_features(samples):
    centers = np.arange(
        0, len(samples), max(160, math.ceil(len(samples) / MAX_COLUMNS))
    )
    width = 512
    window = signal.windows.hann(width, sym=False)
    frequencies = fft.rfftfreq(width, 1 / FS)
    mel = lambda hz: 2595 * np.log10(1 + hz / 700)
    inv = lambda m: 700 * (10 ** (m / 2595) - 1)
    bounds = inv(np.linspace(mel(0), mel(FS / 2), 42))
    bank = np.maximum(
        0,
        np.minimum(
            (frequencies[None, :] - bounds[:-2, None])
            / (bounds[1:-1, None] - bounds[:-2, None]),
            (bounds[2:, None] - frequencies[None, :])
            / (bounds[2:, None] - bounds[1:-1, None]),
        ),
    )
    spectra = []
    melrows = []
    average = np.zeros(len(frequencies))
    for i in range(0, len(centers), 128):
        rows = blocks(samples, centers[i : i + 128], width) * window
        mag = abs(fft.rfft(rows, axis=1)) / window.sum()
        # Single-sided amplitude spectral levels anchored to full-scale input;
        # dB values clipped only for visualization, never substituted for measurements.
        mag[:, 1:-1] *= 2
        power = mag**2
        average += power.sum(axis=0)
        display = np.maximum(-100, 20 * np.log10(np.maximum(mag, 1e-12)))
        spectra.extend(display[:, ::2].round(1).tolist())
        melpower = power @ bank.T
        melrows.extend(
            np.maximum(-100, 10 * np.log10(np.maximum(melpower, 1e-12)))
            .round(1)
            .tolist()
        )
    total = float(average.sum())
    centroid = rounded((average * frequencies).sum() / total) if total > 0 else None
    bands = {}
    for name, a, b in [
        ("low_0_300", 0, 300),
        ("mid_300_3000", 300, 3000),
        ("high_3000_8000", 3000, 8001),
    ]:
        bands[name] = (
            rounded(average[(frequencies >= a) & (frequencies < b)].sum() / total, 5)
            if total > 0
            else None
        )
    times = [round(int(x) * 1000 / FS, 2) for x in centers]
    return (
        {
            "time_ms": times,
            "frequency_hz": frequencies[::2].tolist(),
            "db": spectra,
            "floor_db": -100,
            "units": "dBFS amplitude (Hann 32 ms windows)",
        },
        {
            "time_ms": times,
            "frequency_hz": bounds[1:-1].round(1).tolist(),
            "db": melrows,
            "floor_db": -100,
            "units": "dB relative to full-scale power, triangular mel bands",
        },
        centroid,
        bands,
    )


def distribution(values, prefix, unit):
    """Describe measured events without inferring naturalness or physiology."""
    x=np.asarray([v for v in values if v is not None and np.isfinite(v)],dtype=np.float64)
    return {
        f"{prefix}_p10_{unit}": rounded(np.percentile(x,10)) if len(x) else None,
        f"{prefix}_median_{unit}": rounded(np.median(x)) if len(x) else None,
        f"{prefix}_p90_{unit}": rounded(np.percentile(x,90)) if len(x) else None,
        # Variability requires more than one observed region. Population SD:
        # descriptive dispersion of this recording, not a statistical estimate.
        f"{prefix}_sd_{unit}": rounded(np.std(x)) if len(x)>1 else None,
    }


def region_variation(events, duration_ms):
    pauses=[e for e in events if e["kind"]=="silence" and e["duration_ms"]>=120]
    breaths=[e for e in events if e["kind"]=="candidate_breath"]
    return {
        **distribution([e["duration_ms"] for e in pauses],"pause_duration","ms"),
        **distribution([e["duration_ms"] for e in breaths],"breath_candidate_duration","ms"),
        **distribution([e["rms_dbfs"] for e in breaths],"breath_candidate_rms","dbfs"),
        **distribution([b["start_ms"]-a["start_ms"] for a,b in itertools.pairwise(breaths)],
                       "breath_candidate_spacing","ms"),
        "pause_fraction": rounded(sum(e["duration_ms"] for e in pauses)/duration_ms,5),
        "breath_candidate_count_per_minute": rounded(60000*len(breaths)/duration_ms),
        "event_variation_scope": "Descriptive full measured timeline; pauses include boundary silence, breaths are unvalidated candidates, insufficient observations remain null. Not a naturalness score.",
    }


def regions(samples, pitch):
    width = 320  # exact 20 ms energy blocks
    n = math.ceil(len(samples) / width)
    rms = np.empty(n, dtype=np.float32)
    zcr = np.empty(n, dtype=np.float32)
    for a in range(0, n, 2048):
        b = min(n, a + 2048)
        part = samples[a * width : b * width]
        full = (b - a) * width
        padded = np.pad(part, (0, full - len(part))).reshape((b - a, width))
        rms[a:b] = np.sqrt(np.mean(padded**2, axis=1))
        zcr[a:b] = np.mean(np.diff(np.signbit(padded), axis=1), axis=1)
    # Tail block contains only its actual retained frames.
    tail = samples[(n - 1) * width :]
    if len(tail) < width:
        rms[-1] = np.sqrt(np.mean(tail**2))
        zcr[-1] = np.mean(np.diff(np.signbit(tail))) if len(tail) > 1 else 0
    active_floor = max(
        10 ** (-55 / 20), float(np.quantile(rms, 0.9)) * 10 ** (-32 / 20)
    )
    points = np.array([p["time_ms"] for p in pitch])
    voiced = np.array([p["hz"] is not None for p in pitch])
    target = np.arange(n) * 20
    pix = np.searchsorted(points, target).clip(0, len(points) - 1)
    prev = np.maximum(0, pix - 1)
    pix = np.where(abs(points[prev] - target) <= abs(points[pix] - target), prev, pix)
    close = (
        abs(points[pix] - target) <= 30
    )  # don't label unmeasured intervening frames as voiced
    labels = np.where(rms < active_floor, 0, np.where(voiced[pix] & close, 1, 2))
    group_edges = np.r_[0, np.flatnonzero(labels[:-1] != labels[1:]) + 1, n]
    events = []
    names = ["silence", "detected_speech", "uncertain_non_speech"]
    for a, b in itertools.pairwise(group_edges):
        end = float(min(b * 20, len(samples) * 1000 / FS))
        duration = float(end - a * 20)
        label = names[labels[a]]
        part = samples[a * width : min(b * width, len(samples))]
        e = dbfs(np.sqrt(np.mean(part**2)))
        # Pauses use silence; only non-silent unvoiced noise-like regions in
        # plausible temporal and energy ranges are *candidate* breaths.
        if (
            label == "uncertain_non_speech"
            and 80 <= duration <= 1500
            and float(zcr[a:b].mean()) > 0.12
            and e is not None
            and -55 < e < -18
        ):
            label = "candidate_breath"
        if duration < 40:
            continue
        cutoff = (
            abs(fft.rfft(part[: min(len(part), FS)])) ** 2
            if len(part) > 1
            else np.zeros(1)
        )
        centroid = (
            rounded(
                (cutoff * fft.rfftfreq(min(len(part), FS), 1 / FS)).sum() / cutoff.sum()
            )
            if cutoff.sum() > 0
            else None
        )
        events.append(
            {
                "id": f"event-{a}-{b}",
                "kind": label,
                "start_ms": int(a * 20),
                "end_ms": round(end, 3),
                "duration_ms": round(duration, 3),
                "rms_dbfs": e,
                "spectral_centroid_hz": centroid,
                "candidate_only": label
                in ("candidate_breath", "detected_speech", "uncertain_non_speech"),
                "mean_zcr": rounded(zcr[a:b].mean(), 5),
            }
        )
    # Keep most informative temporal regions for extremely alternating input.
    pause_total = sum(
        e["duration_ms"]
        for e in events
        if e["kind"] == "silence" and e["duration_ms"] >= 120
    )
    pause_count = sum(
        e["kind"] == "silence" and e["duration_ms"] >= 120 for e in events
    )
    breath_total = sum(
        e["duration_ms"] for e in events if e["kind"] == "candidate_breath"
    )
    breath_count = sum(e["kind"] == "candidate_breath" for e in events)
    variation = region_variation(events, len(samples)*1000/FS)
    truncated = len(events) > 5000
    if truncated:
        events = sorted(
            sorted(events, key=lambda e: e["duration_ms"], reverse=True)[:5000],
            key=lambda e: e["start_ms"],
        )
    step = max(1, math.ceil(n / MAX_PITCH))
    energy = [{"time_ms": i * 20, "rms_dbfs": dbfs(rms[i])} for i in range(0, n, step)]
    return (
        events,
        energy,
        rounded(active_floor, 6),
        truncated,
        (pause_count, pause_total, breath_count, breath_total, variation),
    )


def features(settings, original, analysis, meta, transcript):
    samples = read_pcm(analysis)
    duration = len(samples) * 1000 / FS
    pitch = pitch_track(samples, max(320, math.ceil(len(samples) / MAX_PITCH)))
    spec, mel, centroid, bands = spectral_features(samples)
    events, energy, silence_floor, event_truncated, region_stats = regions(
        samples, pitch
    )
    p = np.array([v["hz"] for v in pitch if v["hz"] is not None])
    # A transcript version, not speech detector heuristics, supplies rate.
    count = None
    # whitespace tokens joined within Indic combining marks avoid regex word fragmentation.
    if transcript:
        count = sum(
            any(ch.isalnum() for ch in token) for token in transcript["text"].split()
        )
    native = native_metrics(settings, original, duration)
    if "peak_dbfs" not in native:
        peak = square = 0.0
        clips = 0
        for offset in range(0, len(samples), 65536):
            part = samples[offset : offset + 65536]
            peak = max(peak, float(np.max(np.abs(part))))
            square += float(np.dot(part.astype(np.float64), part.astype(np.float64)))
            clips += int(np.count_nonzero(np.abs(part) >= CLIP_THRESHOLD))
        native.update(
            peak_dbfs=dbfs(peak),
            rms_dbfs=dbfs(np.sqrt(square / len(samples))),
            clipping_sample_count=clips,
            clipping_fraction=rounded(clips / len(samples), 8),
        )
    summary = {
        "duration_ms": round(duration, 3),
        **native,
        "pitch_median_hz": rounded(np.median(p), 1) if len(p) else None,
        "pitch_p10_hz": rounded(np.percentile(p, 10), 1) if len(p) else None,
        "pitch_p90_hz": rounded(np.percentile(p, 90), 1) if len(p) else None,
        "pitch_min_hz": rounded(p.min(), 1) if len(p) else None,
        "pitch_max_hz": rounded(p.max(), 1) if len(p) else None,
        "voiced_pitch_samples": len(p),
        "pitch_frames": len(pitch),
        "pitch_sd_hz": rounded(np.std(p),1) if len(p)>1 else None,
        "voiced_pitch_fraction": rounded(len(p)/len(pitch),5) if pitch else None,
        "pause_count": int(region_stats[0]),
        "pause_duration_ms": round(float(region_stats[1]), 3),
        "breath_candidate_count": int(region_stats[2]),
        "breath_candidate_duration_ms": round(float(region_stats[3]), 3),
        **region_stats[4],
        "speaking_rate_wpm": rounded(count * 60000 / duration, 2)
        if count is not None
        else None,
        "transcript_word_count": count,
        "speaking_rate_scope": "transcript whitespace tokens per full recording minute"
        if transcript
        else None,
        "spectral_centroid_hz": centroid,
        "frequency_bands": bands,
        "silence_threshold_linear": silence_floor,
        "event_display_truncated": event_truncated,
        "clip_threshold_linear": CLIP_THRESHOLD,
    }
    metadata = {
        k: meta[k]
        for k in ("sample_rate", "channels", "mime", "codec", "size", "duration_ms")
    }
    metadata.update(
        analysis_sample_rate=FS,
        analysis_channels=1,
        analysis_representation="canonical 16 kHz mono signed PCM, original preserved",
        pitch_method="normalized autocorrelation 50 ms, 60–500 Hz, periodicity ≥0.72; missing when unvoiced",
        breath_method="experimental noise-like temporal candidate, not a human/AI detector",
    )
    return {
        "summary": summary,
        "metadata": metadata,
        "waveform": waveform(samples),
        "pitch": pitch,
        "energy": energy,
        "spectrogram": spec,
        "mel_spectrogram": mel,
        "events": events,
    }
