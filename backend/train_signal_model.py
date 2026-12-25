"""Reproduce the original CPU-only signal classifier from generated calibration signals."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import struct
from pathlib import Path

from shruti_backend.acoustic_model import (
    FEATURES,
    LABELS,
    MODEL_ID,
    WINDOW,
    classify,
    extract_features,
    scores,
)

SPLITS = {"train": (71821, 400), "validation": (86319, 120), "test": (40157, 160)}


def fixtures(seed, per_class, seen):
    rng = random.Random(seed)
    rows = []
    for target in range(len(LABELS)):
        for i in range(per_class):
            level = (
                10 ** (rng.uniform(-79, -57) / 20)
                if target == 0
                else 10 ** (rng.uniform(-38, -6) / 20)
            )
            freq = rng.uniform(67, 480)
            phase = rng.uniform(0, math.tau)
            harmonic = rng.uniform(0, 0.45)
            color = rng.uniform(-0.6, 0.8)
            nuisance = rng.uniform(0, 0.24)
            prev = 0.0
            wave = []
            for t in range(WINDOW):
                noise = rng.uniform(-1, 1)
                prev = color * prev + (1 - abs(color)) * noise
                angle = math.tau * freq * t / 8000 + phase
                periodic = (
                    math.sin(angle) + harmonic * math.sin(2 * angle + phase)
                ) / (1 + harmonic)
                if target == 0:
                    value = (prev if i % 2 else periodic) * level
                    if seed == SPLITS["train"][0] and i == 0:
                        value = 0.0
                elif target == 1:
                    value = level * (periodic + nuisance * prev)
                else:
                    value = level * (prev + nuisance * periodic)
                value *= 0.8 + 0.2 * math.sin(math.pi * (t + 1) / WINDOW)
                wave.append(round(max(-1, min(32767 / 32768, value)) * 32768) / 32768)
            digest = hashlib.sha256(
                struct.pack("<640h", *(round(x * 32768) for x in wave))
            ).hexdigest()
            if digest in seen:
                raise ValueError("Duplicate calibration PCM across splits.")
            seen.add(digest)
            rows.append((extract_features(wave), target))
    rng.shuffle(rows)
    return rows


def evaluate(rows, model):
    table = {x: dict.fromkeys((*LABELS, "unresolved"), 0) for x in LABELS}
    correct = accepted = 0
    for vals, target in rows:
        label, _ = classify(vals, model)
        table[LABELS[target]][label] += 1
        correct += label == LABELS[target]
        accepted += label != "unresolved"
    return {
        "count": len(rows),
        "correct": correct,
        "accepted": accepted,
        "accuracy_including_abstentions": round(correct / len(rows), 6),
        "accepted_accuracy": round(correct / accepted, 6) if accepted else None,
        "coverage": round(accepted / len(rows), 6),
        "confusion": table,
    }


def train():
    seen = set()
    train_rows, valid_rows, test_rows = [fixtures(*SPLITS[s], seen) for s in SPLITS]
    cols = list(zip(*(vals for vals, _ in train_rows)))
    means = [statistics.mean(c) for c in cols]
    scales = [max(1e-6, statistics.pstdev(c)) for c in cols]
    model = {
        "id": MODEL_ID,
        "labels": list(LABELS),
        "features": list(FEATURES),
        "mean": means,
        "scale": scales,
        "lower": [min(c) - 0.25 * s for c, s in zip(cols, scales)],
        "upper": [max(c) + 0.25 * s for c, s in zip(cols, scales)],
        "weights": [[0.0] * len(FEATURES) for _ in LABELS],
        "bias": [0.0] * len(LABELS),
        "threshold": 0.0,
    }
    # Deterministic full-batch softmax cross-entropy gradient descent with L2.
    for _ in range(220):
        grad = [[0.0] * len(FEATURES) for _ in LABELS]
        bg = [0.0] * len(LABELS)
        for vals, target in train_rows:
            prob = scores(vals, model)
            scaled = [(x - m) / s for x, m, s in zip(vals, means, scales)]
            for k, p in enumerate(prob):
                err = p - (k == target)
                bg[k] += err
                for j, x in enumerate(scaled):
                    grad[k][j] += err * x
        for k in range(len(LABELS)):
            model["bias"][k] -= 0.18 * bg[k] / len(train_rows)
            for j in range(len(FEATURES)):
                model["weights"][k][j] -= 0.18 * (
                    grad[k][j] / len(train_rows) + 0.002 * model["weights"][k][j]
                )
    # Decide threshold on validation only, before examining held-out data.
    for threshold in (0.7, 0.75, 0.8, 0.85, 0.9, 0.95):
        model["threshold"] = threshold
        val = evaluate(valid_rows, model)
        if val["accepted_accuracy"] is not None and val["accepted_accuracy"] >= 0.98:
            break
    model["training"] = {
        "algorithm": "multiclass softmax regression",
        "epochs": 220,
        "learning_rate": 0.18,
        "l2": 0.002,
        "synthetic_only": True,
        "unique_pcm_windows": len(seen),
        "split_seeds": {k: v[0] for k, v in SPLITS.items()},
        "train_count": len(train_rows),
        "validation_count": len(valid_rows),
        "test_count": len(test_rows),
    }
    model["evaluation"] = {
        "validation": evaluate(valid_rows, model),
        "held_out": evaluate(test_rows, model),
    }
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("shruti_backend/model_data/signal_v1.json")
    )
    args = parser.parse_args()
    artifact = train()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(artifact["evaluation"], indent=2))


if __name__ == "__main__":
    main()
