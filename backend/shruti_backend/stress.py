"""Offline repeated-series analysis of actual saved acoustic measurements.

This produces descriptive observations, not voice scores or evidence of a
model defect. It does not generate audio, call providers, or verify reviewers.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import statistics
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from .comparison import (
    METRIC_SPECS,
    _analysis_settings,
    _analysis_version,
    _annotation_status,
    _csv_cell,
    _delta,
    _input_digest,
    _interval,
    _metric,
    _number,
    _review_summary,
    _safe_label,
)

SCHEMA_VERSION = "stress-v1"
SOURCES = ("human", "synthetic", "unknown")
MAX_SERIES_SAMPLES = 32
REGIONS = ("pauses", "breath_candidates", "verified_breaths")
LIMITATIONS = (
    "Descriptive repeated-recording observations only; no naturalness score, voice identity inference, or conclusion that a model is defective.",
    "Source type and match conditions are supplied by the operator, not independently established by this report; the same text, language, voice, settings and recording conditions must be verified separately.",
    "Heuristic breath candidates can be pauses, frication, noise, or other artefacts. They are not measured physiological breaths and cannot establish how often a speaker breathes.",
    "Manual verified-breath regions are distinct exact intervals explicitly marked verified by every annotation for that exact interval. Disagreements are excluded, and overlapping non-identical intervals are not deduplicated. No annotation means no verified observation, not absence of breaths.",
    "Pitch and speech-like activity estimates can be unreliable on silence, unvoiced sound, clipping, noise, or multiple speakers. dBFS is relative to recording gain, not a calibrated physical level.",
    "Group distributions summarize valid recording-level observations with equal recording weights. Region distributions pool valid intervals; recordings with more regions contribute more observations.",
    "Counts refer to selected records or annotated intervals, not independent experiments. Duplicate audio hashes may represent copies of the same recording; they are reported and are not independent observations.",
    "Sample standard deviation requires at least two observed values. Missing values are not converted to zeros. No significance testing or causal conclusion is made.",
    "Recording order is the selected input order, not independently established chronological generation order. Compare repeated syntheses under documented controlled settings and actual listening before generalizing.",
)


def _distribution(values: Sequence[Any]) -> dict[str, Any]:
    valid = [n for value in values if (n := _number(value)) is not None]
    n = len(valid)
    if not n:
        return {
            "count": 0,
            "unavailable_count": len(values),
            "mean": None,
            "min": None,
            "max": None,
            "stddev": None,
        }
    # Decimal avoids overflow when summing otherwise finite numeric values.
    mean = float(sum((Decimal(str(v)) for v in valid), Decimal(0)) / n)
    stddev = None
    if n >= 2:
        try:
            stddev = _number(statistics.stdev(valid))
        except (OverflowError, ValueError, statistics.StatisticsError):
            pass
    return {
        "count": n,
        "unavailable_count": len(values) - n,
        "mean": _number(mean),
        "min": min(valid),
        "max": max(valid),
        "stddev": stddev,
    }


def _bounded_interval(value: Mapping[str, Any], duration: int | float | None):
    coords = _interval(value)
    if coords is None or duration is None:
        return None
    start, end = coords
    # DSP coordinates may be rounded to 4 decimals while duration is separately
    # rounded. Only tolerate that representation error, not out-of-file regions.
    if end > duration + 0.0001 or start >= duration:
        return None
    end = min(end, duration)
    return (start, end) if end > start else None


def _event_rows(
    raw: Any, duration: int | float | None
) -> tuple[list[dict] | None, int | None]:
    if not isinstance(raw, list):
        return None, None
    rows: list[dict] = []
    rejected = 0
    for value in raw:
        coords = (
            _bounded_interval(value, duration) if isinstance(value, Mapping) else None
        )
        if coords is None:
            rejected += 1
            continue
        start, end = coords
        rows.append(
            {
                "start_seconds": start,
                "end_seconds": end,
                "duration_seconds": _delta(start, end),
                "mean_dbfs": _number(value.get("mean_dbfs")),
            }
        )
    # Stable within-recording ordering without modifying the saved analysis.
    return sorted(rows, key=lambda r: (r["start_seconds"], r["end_seconds"])), rejected


def _manual_review(raw: Any, sample_id: str, duration: int | float | None):
    if not isinstance(raw, list):
        return _review_summary(None), None, None
    kept = []
    seen: set[str] = set()
    grouped: dict[tuple[int | float, int | float], set[str]] = {}
    invalid = 0
    for row in raw:
        if not isinstance(row, Mapping):
            invalid += 1
            continue
        foreign = row.get("sample_id")
        if foreign is not None and foreign != sample_id:
            invalid += 1
            continue
        aid = row.get("id")
        if isinstance(aid, str) and aid:
            if aid in seen:
                continue
            seen.add(aid)
        coords = _bounded_interval(row, duration)
        status = _annotation_status(row)
        if coords is None:
            invalid += 1
            # Retain unresolved review metadata, but never credit out-of-file
            # or malformed coordinates as verified/rejected intervals.
            kept.append({"label": "unresolved"})
            continue
        start, end = coords
        kept.append({"label": status, "start": start, "end": end})
        grouped.setdefault(coords, set()).add(status)
    review = _review_summary(kept)
    verified = [
        {
            "start_seconds": start,
            "end_seconds": end,
            "duration_seconds": _delta(start, end),
            "mean_dbfs": None,
        }
        for (start, end), statuses in sorted(grouped.items())
        if statuses == {"verified"}
    ]
    # There is no verified region observation for a recording with zero manual
    # intervals (including an empty annotation list). Do not invent a zero result.
    observed = verified if grouped else None
    return review, observed, invalid


def _identifier(value: Any, length: int, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(rf"[a-f0-9]{{{length}}}", value):
        raise ValueError(f"Invalid saved {field}")
    return value


def _recording(sample: Mapping[str, Any], ordinal: int) -> dict[str, Any]:
    sid = _identifier(sample.get("id"), 32, "sample identifier")
    digest = _identifier(sample.get("sha256"), 64, "audio digest")
    source = sample.get("source")
    if source not in SOURCES:
        raise ValueError("Invalid saved source type")
    analysis = sample.get("analysis")
    if not isinstance(analysis, Mapping):
        raise ValueError("Saved sample is missing acoustic analysis")
    duration, _ = _metric(analysis, "duration_seconds")
    if duration is not None and duration <= 0:
        duration = None
    metrics = {key: _metric(analysis, key)[0] for key, _, _ in METRIC_SPECS}
    metrics["duration_seconds"] = duration
    pauses, malformed_pauses = _event_rows(analysis.get("pauses"), duration)
    candidates, malformed_candidates = _event_rows(
        analysis.get("breath_candidates"), duration
    )
    review, verified, malformed_annotations = _manual_review(
        sample.get("annotations"), sid, duration
    )
    return {
        "ordinal": ordinal,
        "id": sid,
        "name": _safe_label(sample.get("name"), f"Recording {ordinal}"),
        "source": source,
        "sha256": digest,
        "analysis_sha256": _input_digest(analysis),
        "analysis_version": _analysis_version(analysis),
        "analysis_settings": _analysis_settings(analysis),
        "duration_seconds": duration,
        "metrics": metrics,
        "events": {
            "pauses": pauses,
            "breath_candidates": candidates,
            "verified_breaths": verified,
            "manual_breath_review": review,
            "invalid_intervals": {
                "pauses": malformed_pauses,
                "breath_candidates": malformed_candidates,
                "manual_annotations": malformed_annotations,
            },
        },
    }


def _group(recordings: list[dict[str, Any]]) -> dict[str, Any]:
    measures = {
        key: _distribution([r["metrics"][key] for r in recordings])
        for key, _, _ in METRIC_SPECS
    }
    regions = {}
    for kind in REGIONS:
        by_recording = [r["events"][kind] for r in recordings]
        available = [rows for rows in by_recording if rows is not None]
        observed = [event for rows in available for event in rows]
        regions[kind] = {
            "recordings_with_data": len(available),
            "recordings_without_data": len(recordings) - len(available),
            "recordings_with_observed_regions": sum(bool(rows) for rows in available),
            "region_count": len(observed) if available else None,
            "count_per_recording": _distribution(
                [len(rows) if rows is not None else None for rows in by_recording]
            ),
            "duration_seconds": _distribution(
                [row["duration_seconds"] for row in observed]
            ),
            "level_dbfs": _distribution([row["mean_dbfs"] for row in observed]),
        }
    return {
        "recording_count": len(recordings),
        "unique_audio_count": len({r["sha256"] for r in recordings}),
        "measurements": measures,
        "regions": regions,
        "manual_annotations": {
            "recordings_with_manual_intervals": regions["verified_breaths"][
                "recordings_with_data"
            ],
            "verified_records": sum(
                r["events"]["manual_breath_review"]["verified"] or 0 for r in recordings
            ),
            "rejected_records": sum(
                r["events"]["manual_breath_review"]["rejected"] or 0 for r in recordings
            ),
            "unresolved_records": sum(
                r["events"]["manual_breath_review"]["unresolved"] or 0
                for r in recordings
            ),
            "conflicted_exact_intervals": sum(
                r["events"]["manual_breath_review"]["conflicting_regions"] or 0
                for r in recordings
            ),
        },
    }


def analyze_series(
    samples: Sequence[Mapping[str, Any]],
    *,
    name: str = "Repeated audio series",
    context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarize 2–32 distinct saved sample IDs with group-level distributions.

    Each input must carry the actual Hub analysis and audio digest. Identical
    audio digests across distinct sample records are reported explicitly, not
    treated as proof of independent generations. User-supplied matching claims
    remain attestations; no transcript or reviewer identity is disclosed.
    """
    if (
        not isinstance(samples, Sequence)
        or isinstance(samples, (str, bytes))
        or not 2 <= len(samples) <= MAX_SERIES_SAMPLES
    ):
        raise ValueError(f"Select two to {MAX_SERIES_SAMPLES} saved recordings")
    recordings = []
    seen_ids = set()
    for i, sample in enumerate(samples, start=1):
        if not isinstance(sample, Mapping):
            raise ValueError("Each series entry must be a saved recording")
        record = _recording(sample, i)
        if record["id"] in seen_ids:
            raise ValueError("Choose distinct saved recordings")
        seen_ids.add(record["id"])
        recordings.append(record)
    by_hash: dict[str, list[dict[str, Any]]] = {}
    for record in recordings:
        by_hash.setdefault(record["sha256"], []).append(record)
    duplicates = [
        {
            "sha256": digest,
            "sample_ids": [r["id"] for r in records],
            "source_types": sorted({r["source"] for r in records}),
        }
        for digest, records in sorted(by_hash.items())
        if len(records) > 1
    ]
    versions = sorted(
        {r["analysis_version"] for r in recordings if r["analysis_version"]}
    )
    limitations = list(LIMITATIONS)
    if len(versions) != 1 or any(not r["analysis_version"] for r in recordings):
        limitations.append(
            "Analysis versions are mixed or missing. Verify method compatibility before interpretation."
        )
    setting_digests = {
        _input_digest(r["analysis_settings"])
        for r in recordings
        if r["analysis_settings"]
    }
    if len(setting_digests) > 1:
        limitations.append(
            "Reported analysis settings or adaptive thresholds differ among the selected recordings."
        )
    if (
        len({r["metrics"]["sample_rate"] for r in recordings}) > 1
        or len({r["metrics"]["channels"] for r in recordings}) > 1
    ):
        limitations.append("Sampling rates or channel counts differ among selections.")
    if duplicates:
        limitations.append(
            "One or more audio digests repeat in this selection. All rows are retained, but independence is not established."
        )
    context_info = {
        key: context.get(key)
        if isinstance(context, Mapping) and isinstance(context.get(key), bool)
        else None
        for key in (
            "text_matched",
            "language_matched",
            "voice_matched",
            "settings_matched",
            "conditions_matched",
        )
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "name": _safe_label(name, "Repeated audio series"),
        "recording_count": len(recordings),
        "unique_audio_count": len(by_hash),
        "context": {"operator_attested": context_info, "independently_verified": False},
        "analysis_versions": versions,
        "recordings": recordings,
        "groups": {
            source: _group([r for r in recordings if r["source"] == source])
            for source in SOURCES
        },
        "overall": _group(recordings),
        "duplicate_audio": duplicates,
        "limitations": limitations,
    }


def stress_json(report: Mapping[str, Any]) -> str:
    return (
        json.dumps(
            report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
        )
        + "\n"
    )


def stress_csv(report: Mapping[str, Any]) -> str:
    """Long-form CSV of measured values, group/region distributions and provenance."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    columns = [
        "section",
        "source",
        "recording_id",
        "ordinal",
        "metric",
        "unit",
        "value",
        "count",
        "unavailable_count",
        "mean",
        "min",
        "max",
        "stddev",
        "start_seconds",
        "end_seconds",
        "notes",
    ]
    writer.writerow(columns)
    specs = {key: unit for key, _, unit in METRIC_SPECS}

    def emit(**data):
        writer.writerow([_csv_cell(data.get(column)) for column in columns])

    emit(section="metadata", metric="name", value=report["name"])
    emit(section="metadata", metric="schema_version", value=report["schema_version"])
    emit(
        section="metadata",
        metric="recording_count",
        unit="count",
        value=report["recording_count"],
    )
    emit(
        section="metadata",
        metric="unique_audio_count",
        unit="count",
        value=report["unique_audio_count"],
    )
    for recording in report["recordings"]:
        fields = {
            "source": recording["source"],
            "recording_id": recording["id"],
            "ordinal": recording["ordinal"],
        }
        for key in ("name", "sha256", "analysis_sha256", "analysis_version"):
            emit(
                section="recording_metadata", metric=key, value=recording[key], **fields
            )
        for key, value in sorted(recording["analysis_settings"].items()):
            emit(
                section="analysis_setting",
                metric=key,
                value=json.dumps(value, separators=(",", ":"))
                if isinstance(value, list)
                else value,
                **fields,
            )
        for key, value in recording["metrics"].items():
            emit(
                section="recording_metric",
                metric=key,
                unit=specs[key],
                value=value,
                **fields,
            )
        for kind in REGIONS:
            events = recording["events"][kind]
            if events is None:
                emit(
                    section="region_availability",
                    metric=kind,
                    notes="unavailable",
                    **fields,
                )
                continue
            emit(
                section="region_availability",
                metric=kind,
                unit="count",
                value=len(events),
                **fields,
            )
            for event in events:
                interval = {
                    "start_seconds": event["start_seconds"],
                    "end_seconds": event["end_seconds"],
                }
                emit(
                    section=kind,
                    metric="duration_seconds",
                    unit="s",
                    value=event["duration_seconds"],
                    **interval,
                    **fields,
                )
                if event["mean_dbfs"] is not None:
                    emit(
                        section=kind,
                        metric="mean_region_level",
                        unit="dBFS",
                        value=event["mean_dbfs"],
                        **interval,
                        **fields,
                    )
        review = recording["events"]["manual_breath_review"]
        for key in ("verified", "rejected", "unresolved", "conflicting_regions"):
            emit(
                section="manual_annotation_records",
                metric=key,
                unit="count",
                value=review[key],
                **fields,
            )
    for source, group in [*(report["groups"].items()), ("all", report["overall"])]:
        emit(
            section="group_metadata",
            source=source,
            metric="recording_count",
            unit="count",
            value=group["recording_count"],
        )
        emit(
            section="group_metadata",
            source=source,
            metric="unique_audio_count",
            unit="count",
            value=group["unique_audio_count"],
        )
        for key, distribution in group["measurements"].items():
            emit(
                section="group_measurements",
                source=source,
                metric=key,
                unit=specs[key],
                **distribution,
            )
        for kind, stats in group["regions"].items():
            for key in (
                "recordings_with_data",
                "recordings_without_data",
                "recordings_with_observed_regions",
                "region_count",
            ):
                emit(
                    section=kind + "_availability",
                    source=source,
                    metric=key,
                    unit="count",
                    value=stats[key],
                )
            for key, unit in (
                ("count_per_recording", "count"),
                ("duration_seconds", "s"),
                ("level_dbfs", "dBFS"),
            ):
                emit(
                    section=kind + "_distribution",
                    source=source,
                    metric=key,
                    unit=unit,
                    **stats[key],
                )
    for key, value in report["context"]["operator_attested"].items():
        emit(
            section="operator_attestation",
            metric=key,
            value=value,
            notes="not independently verified",
        )
    for duplicate in report["duplicate_audio"]:
        emit(
            section="duplicate_audio",
            metric="sha256",
            value=duplicate["sha256"],
            count=len(duplicate["sample_ids"]),
            notes=" ".join(duplicate["sample_ids"]),
        )
    for i, limitation in enumerate(report["limitations"], start=1):
        emit(section="limitation", metric=i, notes=limitation)
    emit(
        section="metadata",
        metric="report_sha256",
        value=hashlib.sha256(stress_json(report).encode("utf-8")).hexdigest(),
    )
    return stream.getvalue()
