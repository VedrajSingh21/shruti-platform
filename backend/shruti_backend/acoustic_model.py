"""Shruti Signal v1: a learned signal-pattern triage model, not a speech detector."""

from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from importlib.resources import files

from .acoustics import ANALYSIS_RATE, _decode_pcm, _pcm_chunks, _resample

MODEL_ID = "shruti-signal-v1"
LABELS = ("quiet_signal", "periodic_signal", "noise_like_signal")
FEATURES = ("rms_dbfs", "zero_crossing_rate", "periodicity", "crest_factor", "lag_one")
WINDOW = 640  # 80 ms @ 8kHz
MAX_WINDOWS = 300


def extract_features(samples):
    """Fixed-length, amplitude and autocorrelation features; independent of labels."""
    n = len(samples)
    if n != WINDOW:
        raise ValueError("Signal model expects exactly 640 analysis samples.")
    rms = math.sqrt(sum(x * x for x in samples) / n)
    mean = sum(samples) / n
    centered = [x - mean for x in samples]
    energy = sum(x * x for x in centered)

    def corr(lag):
        left, right = centered[:-lag], centered[lag:]
        denom = math.sqrt(sum(x * x for x in left) * sum(x * x for x in right))
        return sum(a * b for a, b in zip(left, right)) / denom if denom > 1e-12 else 0.0

    return [
        max(-120.0, 20 * math.log10(max(rms, 1e-6))),
        sum((a < 0) != (b < 0) for a, b in zip(centered, centered[1:])) / (n - 1),
        max(0.0, max(corr(lag) for lag in range(16, 124, 2)))
        if energy > 1e-10
        else 0.0,
        min(20.0, max(abs(x) for x in samples) / max(rms, 1e-6)),
        corr(1),
    ]


def scores(values, model):
    scaled = [(x - m) / s for x, m, s in zip(values, model["mean"], model["scale"])]
    logits = [
        b + sum(w * x for w, x in zip(row, scaled))
        for b, row in zip(model["bias"], model["weights"])
    ]
    e = [math.exp(x - max(logits)) for x in logits]
    return [x / sum(e) for x in e]


def classify(values, model):
    probabilities = scores(values, model)
    best = max(range(len(LABELS)), key=probabilities.__getitem__)
    score = probabilities[best]
    # Feature bounds flag extrapolation; this is not a guarantee of OOD detection.
    # Digital silence has a crest factor of zero and is allowed by calibration bounds.
    in_range = all(
        lo <= x <= hi for x, lo, hi in zip(values, model["lower"], model["upper"])
    )
    label = LABELS[best] if in_range and score >= model["threshold"] else "unresolved"
    return label, round(score, 4)


@lru_cache(maxsize=1)
def model_artifact():
    raw = files("shruti_backend").joinpath("model_data/signal_v1.json").read_bytes()
    model = json.loads(raw)
    if (
        model["id"] != MODEL_ID
        or model["labels"] != list(LABELS)
        or model["features"] != list(FEATURES)
    ):
        raise ValueError("Incompatible Shruti Signal model artifact.")
    return model, hashlib.sha256(raw).hexdigest()


def model_info():
    model, digest = model_artifact()
    return {
        "id": MODEL_ID,
        "sha256": digest,
        "labels": list(LABELS),
        "features": list(FEATURES),
        "threshold": model["threshold"],
        "training": model["training"],
        "evaluation": model["evaluation"],
        "scope": "Artificial non-speech signal calibration only. Not validated on real voices or breaths.",
    }


def inspect_signal(raw: bytes):
    rate, channels, bits, data = _pcm_chunks(raw)
    native, clipping = _decode_pcm(data, channels, bits)
    waveform = _resample(native, rate)
    model, digest = model_artifact()
    total = len(waveform) // WINDOW
    # Sample evenly across long clips; no claim of continuous coverage.
    indices = (
        list(range(total))
        if total <= MAX_WINDOWS
        else [round(i * (total - 1) / (MAX_WINDOWS - 1)) for i in range(MAX_WINDOWS)]
    )
    counts = dict.fromkeys((*LABELS, "unresolved"), 0)
    windows = []
    for i in indices:
        label, score = classify(
            extract_features(waveform[i * WINDOW : (i + 1) * WINDOW]), model
        )
        counts[label] += 1
        windows.append(
            {
                "start_seconds": round(i * WINDOW / ANALYSIS_RATE, 6),
                "end_seconds": round((i + 1) * WINDOW / ANALYSIS_RATE, 6),
                "label": label,
                "model_score": score,
            }
        )
    return {
        "model_id": MODEL_ID,
        "model_sha256": digest,
        "audio_sha256": hashlib.sha256(raw).hexdigest(),
        "window_ms": 80,
        "total_full_windows": total,
        "evaluated_windows": len(windows),
        "counts": counts,
        "windows": windows,
        "warnings": [
            "Scores are uncalibrated model outputs, not probabilities of speech or breath.",
            "Training and held-out evaluation use only artificial non-speech signals; real recording accuracy is unknown.",
            "A periodic signal is not necessarily a voice, and noise is not necessarily breath.",
            "Only full 80 ms windows are evaluated; longer recordings are sampled.",
        ]
        + (["Clipping may distort predictions."] if clipping else [])
        + (
            ["Stereo is averaged; opposite-phase audio can cancel."]
            if channels == 2
            else []
        )
        + (["Recording is too short for a complete window."] if not total else []),
    }
