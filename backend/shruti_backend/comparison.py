"""Descriptive, reproducible acoustic comparisons; never a naturalness score.

An acoustic difference is an observation, not proof of a model defect. This module
has no provider, file, network, or database access. It accepts measured analysis
records (or profile aggregates) and optional independent manual annotations.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import statistics
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

SCHEMA_VERSION = "comparison-v1"
# Stable ordering makes repeated exports directly diffable.
METRIC_SPECS = (
    ("duration_seconds", "Recording duration", "s"),
    ("sample_rate", "Sampling rate", "Hz"),
    ("channels", "Channel count", "channels"),
    ("rms_dbfs", "Root mean square level", "dBFS"),
    ("peak_dbfs", "Peak level", "dBFS"),
    ("clipping_ratio", "Clipped sample fraction", "ratio"),
    ("silence_ratio", "Estimated silence fraction", "ratio"),
    ("speech_like_ratio", "Estimated speech-like fraction", "ratio"),
    ("pause_count", "Detected pause count", "count"),
    ("mean_pause_seconds", "Mean detected pause duration", "s"),
    ("candidate_breath_count", "Heuristic breath candidate count", "count"),
    ("mean_candidate_breath_seconds", "Mean heuristic breath candidate duration", "s"),
    ("median_pitch_hz", "Median estimated pitch", "Hz"),
    ("pitch_min_hz", "Minimum estimated pitch", "Hz"),
    ("pitch_max_hz", "Maximum estimated pitch", "Hz"),
    ("intensity_range_db", "Intensity range", "dB"),
)
META_KEYS = frozenset({"duration_seconds", "sample_rate", "channels"})
GENERAL_LIMITATIONS = (
    "Descriptive measurements only: no naturalness, identity, speaker verification, or quality score.",
    "A detected acoustic gap may be a pause, silence, noise, or recording artefact; it is not by itself a linguistic pause.",
    "Breath candidates are heuristic acoustic regions, not confirmed breaths. Human-verified annotations require actual independent listening.",
    "Pitch and activity estimates may be unreliable in noisy, silent, unvoiced, clipped, or multi-speaker recordings.",
    "Relative dBFS and dB measurements are not calibrated sound pressure levels; recording gain, distance and device can confound them.",
    "Compare matched text, language, voice, recording conditions and analysis settings where appropriate. Uncontrolled differences are not attributable to model behavior.",
    "One recording per arm (or a small reference profile) does not establish statistical significance or causal effects. Report repeats and controls before generalizing.",
    "Manual review counts are annotation records. Verified regions count distinct exact intervals unanimously marked verified; conflicted intervals are excluded. Overlapping but non-identical intervals are not deduplicated.",
    "Region duration variability is sample standard deviation (at least two measured intervals). Region level is the arithmetic mean of provided dBFS observations, not a calibrated measure of breathing effort.",
)


def _number(value: Any) -> int | float | None:
    """Reject booleans, strings and NaN rather than silently coercing unknown data."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        if not math.isfinite(value):
            return None
    except OverflowError:
        return None
    return value


def _delta(left: Any, right: Any) -> int | float | None:
    a, b = _number(left), _number(right)
    if a is None or b is None:
        return None
    if isinstance(a, int) and isinstance(b, int):
        return b - a
    # Avoid the common 0.3 - 0.1 = 0.1999999 representation in exports.
    try:
        value = float(Decimal(str(b)) - Decimal(str(a)))
    except (ArithmeticError, ValueError, OverflowError):
        return None
    return _number(value)


def _safe_label(value: str, default: str) -> str:
    if not isinstance(value, str):
        return default
    # Keep export titles compact and remove control characters.
    return (
        " ".join("".join(ch if ch.isprintable() else " " for ch in value).split())[:120]
        or default
    )


def _scalar_stat(value: Any) -> tuple[int | float | None, str | None]:
    direct = _number(value)
    if direct is not None:
        return direct, "recording"
    if isinstance(value, Mapping):
        # Stored profiles may expose an aggregate instead of a single observation.
        for stat in ("median", "mean", "value"):
            v = _number(value.get(stat))
            if v is not None:
                return v, stat
    return None, None


def _profile_sources(data: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    sources = data.get("sources")
    if data.get("kind") != "acoustic_reference" or not isinstance(sources, list):
        return []
    return [source for source in sources if isinstance(source, Mapping)]


def _analysis_version(data: Mapping[str, Any]) -> str | None:
    version = data.get("version")
    if isinstance(version, str):
        return version
    sources = _profile_sources(data)
    versions = [source.get("analysis_version") for source in sources]
    if versions and all(isinstance(v, str) and v == versions[0] for v in versions):
        return versions[0]
    return None


def _metric(data: Mapping[str, Any], key: str) -> tuple[int | float | None, str | None]:
    measured = data.get("metrics")
    measured = measured if isinstance(measured, Mapping) else {}
    value = data.get(key) if key in META_KEYS and key in data else measured.get(key)
    metric, statistic = _scalar_stat(value)
    if metric is not None:
        return metric, statistic
    # Profile metadata has rates/channels per source rather than an aggregate.
    # Report a common value only when every source is known and agrees.
    if key in {"sample_rate", "channels"}:
        values = [_number(source.get(key)) for source in _profile_sources(data)]
        if values and values[0] is not None and all(v == values[0] for v in values):
            return values[0], "common"
    return None, None


def _input_digest(data: Mapping[str, Any]) -> str | None:
    """Fingerprint the exact supplied analysis/profile document if it is valid JSON."""
    try:
        encoded = json.dumps(
            data,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, OverflowError):
        return None
    return hashlib.sha256(encoded).hexdigest()


def _interval(row: Mapping[str, Any]) -> tuple[int | float, int | float] | None:
    start = _number(row.get("start", row.get("start_seconds", row.get("start_sec"))))
    end = _number(row.get("end", row.get("end_seconds", row.get("end_sec"))))
    if start is not None and end is not None and 0 <= start < end:
        return start, end
    return None


def _explicit_interval_duration(row: Mapping[str, Any]) -> int | float | None:
    coords = _interval(row)
    return _delta(*coords) if coords is not None else None


def _interval_duration(row: Mapping[str, Any]) -> int | float | None:
    measured = _explicit_interval_duration(row)
    if measured is not None:
        return measured
    # Some historical candidate records provide a duration but no coordinates.
    # This fallback is never used to verify a manual annotation.
    value = _number(row.get("duration_seconds"))
    return value if value is not None and value > 0 else None


def _median_duration(values: list[int | float]) -> float | None:
    if not values:
        return None
    ordered = sorted(Decimal(str(value)) for value in values)
    middle = len(ordered) // 2
    return float(
        ordered[middle]
        if len(ordered) % 2
        else (ordered[middle - 1] + ordered[middle]) / 2
    )


def _regions(rows: Any) -> dict[str, Any]:
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return {
            "count": None,
            "measured_count": None,
            "mean_duration_seconds": None,
            "median_duration_seconds": None,
            "total_duration_seconds": None,
            "min_duration_seconds": None,
            "max_duration_seconds": None,
            "duration_stddev_seconds": None,
            "mean_region_dbfs": None,
            "region_level_range_db": None,
        }
    durations = []
    levels = []
    for row in rows:
        if isinstance(row, Mapping):
            value = _interval_duration(row)
            if value is not None:
                durations.append(value)
                level = _number(row.get("mean_dbfs"))
                if level is not None:
                    levels.append(level)
    # Sum in decimal space to preserve simple decimal durations in the export.
    total = sum((Decimal(str(value)) for value in durations), Decimal(0))
    return {
        "count": len(rows),
        "measured_count": len(durations),
        "mean_duration_seconds": float(total / len(durations)) if durations else None,
        "median_duration_seconds": _median_duration(durations),
        "total_duration_seconds": float(total)
        if durations
        else (0.0 if not rows else None),
        "min_duration_seconds": min(durations) if durations else None,
        "max_duration_seconds": max(durations) if durations else None,
        "duration_stddev_seconds": statistics.stdev(durations)
        if len(durations) > 1
        else None,
        "mean_region_dbfs": statistics.fmean(levels) if levels else None,
        "region_level_range_db": _delta(min(levels), max(levels)) if levels else None,
    }


def _annotation_status(row: Mapping[str, Any]) -> str:
    # The Hub stores explicit statuses; never promote an automatic region or guess
    # from free-text notes. Different review UIs may use status/verification.
    value = row.get("status", row.get("verification", row.get("label")))
    if isinstance(value, str) and value in {"verified", "rejected", "unresolved"}:
        return value
    return "unresolved"


def _review_summary(annotations: Sequence[Mapping[str, Any]] | None) -> dict[str, Any]:
    if annotations is None:
        return {
            "provided": False,
            "verified": None,
            "rejected": None,
            "unresolved": None,
            "verified_regions": _regions(None),
            "conflicting_regions": None,
        }
    grouped: dict[str, list[Mapping[str, Any]]] = {
        "verified": [],
        "rejected": [],
        "unresolved": [],
    }
    seen_ids: set[str] = set()
    by_interval: dict[tuple[int | float, int | float], set[str]] = {}
    for row in annotations:
        if not isinstance(row, Mapping):
            continue
        identifier = row.get("id")
        if isinstance(identifier, str) and identifier:
            if identifier in seen_ids:
                continue
            seen_ids.add(identifier)
        status = _annotation_status(row)
        # An attestation of a verified acoustic breath must identify a measured
        # interval. Malformed entries remain unresolved, never count as evidence.
        coords = _interval(row)
        if status == "verified" and coords is None:
            status = "unresolved"
        grouped[status].append(row)
        if coords is not None:
            by_interval.setdefault(coords, set()).add(status)
    verified_regions = [
        {"start": start, "end": end}
        for (start, end), statuses in sorted(by_interval.items())
        if statuses == {"verified"}
    ]
    return {
        "provided": True,
        **{status: len(rows) for status, rows in grouped.items()},
        "verified_regions": _regions(verified_regions),
        "conflicting_regions": sum(
            "verified" in statuses and len(statuses) > 1
            for statuses in by_interval.values()
        ),
    }


def _analysis_settings(data: Mapping[str, Any]) -> dict[str, Any]:
    raw = data.get("settings", data.get("config"))
    if not isinstance(raw, Mapping):
        return {}
    allowed = (
        "silence_threshold_dbfs",
        "energy_frame_ms",
        "minimum_pause_seconds",
        "pitch_search_hz",
        "breath_candidate_duration_seconds",
        "spectrogram_fft_size",
        "spectrogram_window_ms",
        "clipping_abs_threshold",
    )
    result = {}
    for key in allowed:
        raw_value = raw.get(key)
        value = _number(raw_value)
        if value is not None:
            result[key] = value
        elif isinstance(raw_value, list) and len(raw_value) <= 12:
            values = [_number(v) for v in raw_value]
            if all(v is not None for v in values):
                result[key] = values
    return result


def _side(data: Mapping[str, Any], label: str) -> dict[str, Any]:
    raw_warnings = data.get("warnings")
    warnings = (
        [str(w)[:300] for w in raw_warnings[:20] if isinstance(w, str)]
        if isinstance(raw_warnings, list)
        else []
    )
    return {
        "label": label,
        "analysis_version": _analysis_version(data),
        "analysis_settings": _analysis_settings(data),
        "input_sha256": _input_digest(data),
        "sample_count": len(_profile_sources(data))
        or _number(data.get("sample_count"))
        or (None if data.get("kind") == "acoustic_reference" else 1),
        **{
            key: _metric(data, key)[0]
            for key in ("duration_seconds", "sample_rate", "channels")
        },
        "metrics": {
            key: _metric(data, key)[0]
            for key, _, _ in METRIC_SPECS
            if key not in META_KEYS
        },
        "warnings": warnings,
        "profile_source_refs": [
            {"sample_id": source.get("sample_id"), "sha256": source.get("sha256")}
            for source in _profile_sources(data)
            if isinstance(source.get("sample_id"), str)
            and re.fullmatch(r"[a-f0-9]{32}", source["sample_id"])
            and isinstance(source.get("sha256"), str)
            and re.fullmatch(r"[a-f0-9]{64}", source["sha256"])
        ],
    }


def compare_audio(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    *,
    left_annotations: Sequence[Mapping[str, Any]] | None = None,
    right_annotations: Sequence[Mapping[str, Any]] | None = None,
    left_label: str = "Reference",
    right_label: str = "Candidate",
    context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare two acoustic analyses or metric aggregates without judging quality.

    Every delta is ``right - left`` in the metric's stated units. Missing and
    nonfinite measurements remain null. An aggregate metric may be supplied as
    {"median": value} or {"mean": value}; the selected statistic is explicit.
    Manual annotations must identify measured intervals and have a status of
    verified/rejected/unresolved. The module cannot authenticate the reviewer.
    Context is deliberately limited to a label and match-status descriptors;
    credentials, raw utterances and arbitrary nested metadata are not exported.
    """
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        raise ValueError("Comparison inputs must be analysis objects")
    labels = _safe_label(left_label, "Reference"), _safe_label(right_label, "Candidate")
    rows = []
    for key, label, unit in METRIC_SPECS:
        a, a_stat = _metric(left, key)
        b, b_stat = _metric(right, key)
        rows.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "left": a,
                "right": b,
                "delta": _delta(a, b),
                "left_statistic": a_stat,
                "right_statistic": b_stat,
            }
        )
    limits = list(GENERAL_LIMITATIONS)
    a_version, b_version = _analysis_version(left), _analysis_version(right)
    if a_version is None or b_version is None or a_version != b_version:
        limits.append(
            "Analysis versions are missing or differ; verify method compatibility before interpreting deltas."
        )
    if any(
        r["left_statistic"] not in {None, "recording"}
        or r["right_statistic"] not in {None, "recording"}
        for r in rows
    ):
        limits.append(
            "A profile aggregate represents its recorded statistic rather than a single utterance; compare like statistics when possible."
        )
    a_rate, b_rate = _metric(left, "sample_rate")[0], _metric(right, "sample_rate")[0]
    a_channels, b_channels = _metric(left, "channels")[0], _metric(right, "channels")[0]
    if a_rate != b_rate or a_channels != b_channels:
        limits.append(
            "Sampling rate or channel count differs; recording configuration can affect measured features."
        )
    a_settings, b_settings = _analysis_settings(left), _analysis_settings(right)
    if a_settings and b_settings and a_settings != b_settings:
        limits.append(
            "Reported acoustic-analysis settings or adaptive thresholds differ; intensity/activity differences may reflect these conditions."
        )
    context_info = {}
    if isinstance(context, Mapping):
        for name in (
            "comparison_type",
            "left_source",
            "right_source",
            "text_matched",
            "settings_matched",
            "language_matched",
        ):
            value = context.get(name)
            if isinstance(value, bool):
                context_info[name] = value
            elif isinstance(value, str):
                context_info[name] = _safe_label(value, "unknown")
        # These optional identifiers are machine provenance, not user notes.
        for key, length in (
            ("left_id", 32),
            ("right_id", 32),
            ("left_sha256", 64),
            ("right_sha256", 64),
        ):
            value = context.get(key)
            if isinstance(value, str) and re.fullmatch(rf"[a-f0-9]{{{length}}}", value):
                context_info[key] = value
    return {
        "schema_version": SCHEMA_VERSION,
        "delta_definition": "right minus left",
        "left": _side(left, labels[0]),
        "right": _side(right, labels[1]),
        "context": context_info,
        "metrics": rows,
        "events": {
            name: {
                "pauses": _regions(data.get("pauses")),
                "breath_candidates": _regions(data.get("breath_candidates")),
                "manual_breath_review": _review_summary(annotations),
            }
            for name, data, annotations in (
                ("left", left, left_annotations),
                ("right", right, right_annotations),
            )
        },
        "limitations": limits,
    }


def comparison_json(report: Mapping[str, Any]) -> str:
    """Stable JSON output; no generated timestamp or non-standard NaN."""
    return (
        json.dumps(
            report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
        )
        + "\n"
    )


def _csv_cell(value: Any) -> Any:
    # Avoid formula injection when labels are opened in spreadsheet programs.
    if isinstance(value, str) and value.startswith(
        ("=", "+", "-", "@", "\t", "\r", "\n")
    ):
        return "'" + value
    return "" if value is None else value


def comparison_csv(report: Mapping[str, Any]) -> str:
    """Reproducible row-oriented metric and event export with explicit missing cells."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "section",
            "metric",
            "label",
            "unit",
            "left",
            "right",
            "delta",
            "left_statistic",
            "right_statistic",
        ]
    )
    for row in report["metrics"]:
        writer.writerow(
            [
                _csv_cell(x)
                for x in (
                    "metric",
                    row["key"],
                    row["label"],
                    row["unit"],
                    row["left"],
                    row["right"],
                    row["delta"],
                    row["left_statistic"],
                    row["right_statistic"],
                )
            ]
        )
    for section in ("pauses", "breath_candidates"):
        for key, unit in (
            ("count", "count"),
            ("measured_count", "count"),
            ("mean_duration_seconds", "s"),
            ("median_duration_seconds", "s"),
            ("total_duration_seconds", "s"),
            ("min_duration_seconds", "s"),
            ("max_duration_seconds", "s"),
            ("duration_stddev_seconds", "s"),
            ("mean_region_dbfs", "dBFS"),
            ("region_level_range_db", "dB"),
        ):
            a, b = (report["events"][side][section][key] for side in ("left", "right"))
            writer.writerow(
                [
                    section,
                    key,
                    key.replace("_", " "),
                    unit,
                    _csv_cell(a),
                    _csv_cell(b),
                    _csv_cell(_delta(a, b)),
                    "",
                    "",
                ]
            )
    for key in ("verified", "rejected", "unresolved", "conflicting_regions"):
        a, b = (
            report["events"][side]["manual_breath_review"][key]
            for side in ("left", "right")
        )
        writer.writerow(
            [
                "manual_breath_review",
                key,
                key,
                "count",
                _csv_cell(a),
                _csv_cell(b),
                _csv_cell(_delta(a, b)),
                "",
                "",
            ]
        )
    for key, unit in (
        ("count", "count"),
        ("mean_duration_seconds", "s"),
        ("median_duration_seconds", "s"),
        ("total_duration_seconds", "s"),
        ("min_duration_seconds", "s"),
        ("max_duration_seconds", "s"),
        ("duration_stddev_seconds", "s"),
    ):
        a, b = (
            report["events"][side]["manual_breath_review"]["verified_regions"][key]
            for side in ("left", "right")
        )
        writer.writerow(
            [
                "verified_breath_regions",
                key,
                key.replace("_", " "),
                unit,
                _csv_cell(a),
                _csv_cell(b),
                _csv_cell(_delta(a, b)),
                "",
                "",
            ]
        )
    # Include reproducible provenance for the full JSON report; labels are separate
    # metadata rows, not column names, so machine readers keep a stable schema.
    for side in ("left", "right"):
        for key in ("label", "analysis_version", "sample_count", "input_sha256"):
            values = [None, None]
            values[0 if side == "left" else 1] = report[side].get(key)
            writer.writerow(
                ["metadata", key, key, "", *map(_csv_cell, values), "", "", ""]
            )
    for key, value in sorted(report.get("context", {}).items()):
        writer.writerow(["context", key, key, "", _csv_cell(value), "", "", "", ""])
    for i, limitation in enumerate(report["limitations"], start=1):
        writer.writerow(
            ["limitation", i, _csv_cell(limitation), "", "", "", "", "", ""]
        )
    writer.writerow(
        [
            "metadata",
            "report_sha256",
            "Full JSON SHA-256",
            "",
            hashlib.sha256(comparison_json(report).encode("utf-8")).hexdigest(),
            "",
            "",
            "",
            "",
        ]
    )
    return stream.getvalue()
