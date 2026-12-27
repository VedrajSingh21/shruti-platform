"""Validate only documented Saaras response fields; preserve real timing values."""

import hashlib
import math
import re

from ..provider import ProviderError


def bad(code="invalid_transcript_response"):
    return ProviderError("asr", kind=code, outcome_unknown=True)


def times(start, end, duration):
    if start is None and end is None:
        return None, None
    if (
        type(start) not in (int, float)
        or type(end) not in (int, float)
        or not math.isfinite(start)
        or not math.isfinite(end)
        or not 0 <= start <= end <= duration + 1e-6
    ):
        raise bad("invalid_provider_timestamps")
    return start, end


def text_value(value, limit=200000):
    if not isinstance(value, str) or len(value) > limit or not value.strip():
        raise bad()
    return value


# Saaras word timing is rounded to milliseconds; segment examples use
# centiseconds. Accept at most half the documented/display precision past EOF,
# retaining the original number. Do not repair otherwise invalid timestamps.
ROUNDING_TOLERANCE = {"words": 0.0005, "segments": 0.005}


def timestamp_rows(body, field, duration):
    rows = body.get(field)
    if rows is None:
        return None
    if not isinstance(rows, list) or len(rows) > 60000:
        raise bad("invalid_provider_timestamps")
    output = []
    last = -1
    for row in rows:
        if not isinstance(row, dict):
            raise bad("invalid_provider_timestamps")
        word = text_value(row.get("text"), 8000)
        reported_start, reported_end = row.get("start"), row.get("end")
        adjustment = None
        if (
            type(reported_start) in (int, float)
            and type(reported_end) in (int, float)
            and math.isfinite(reported_start)
            and math.isfinite(reported_end)
            and 0 <= reported_start <= duration < reported_end
            and reported_end - duration <= ROUNDING_TOLERANCE.get(field, 0) + 1e-9
        ):
            # The media duration is authoritative for playable regions. Keep
            # the exact provider end separately; this is not a measured word
            # boundary or a license to tolerate larger out-of-range values.
            start, end = times(reported_start, duration, duration)
            adjustment = {"reported_end": reported_end, "bounded_end": end,
                          "reason": "provider_rounding_at_audio_boundary"}
        else:
            start, end = times(reported_start, reported_end, duration)
        if start is not None:
            if start < last:
                raise bad("unordered_provider_timestamps")
            last = start
        item = {"text": word, "start": start, "end": end}
        if adjustment is not None:
            item["timing_adjustment"] = adjustment
        output.append(item)
    return output


def normalize(body, op, duration):
    if not isinstance(body, dict):
        raise bad()
    transcript = text_value(body.get("transcript"))
    result = {
        "transcript": transcript,
        "mode": op.mode,
        "requested_language": op.language,
    }
    if isinstance(body.get("request_id"), str) and 0 < len(body["request_id"]) <= 512:
        result["provider_request_id_digest"] = hashlib.sha256(
            body["request_id"].encode()
        ).hexdigest()
    language = body.get("language_code")
    if language is not None:
        if not isinstance(language, str) or not re.fullmatch(
            r"[A-Za-z]{2,4}(?:-[A-Za-z0-9]{2,8}){0,3}", language
        ):
            raise bad("invalid_detected_language")
        result["language_code"] = language
    probability = body.get("language_probability")
    if probability is not None:
        if (
            type(probability) not in (int, float)
            or not math.isfinite(probability)
            or not 0 <= probability <= 1
        ):
            raise bad("invalid_language_probability")
        result["language_probability"] = probability
    for field in ("segments", "words"):
        rows = timestamp_rows(body, field, duration)
        if rows is not None:
            result[field] = rows
    diarized = body.get("diarized_transcript")
    if diarized is not None:
        if not op.batch or not op.diarization or not isinstance(diarized, dict):
            raise bad("unexpected_diarization")
        rows = diarized.get("entries")
        if not isinstance(rows, list) or len(rows) > 60000:
            raise bad("invalid_diarization")
        normalized = []
        last = -1
        for row in rows:
            if not isinstance(row, dict):
                raise bad("invalid_diarization")
            speaker = row.get("speaker_id")
            if not isinstance(speaker, str) or not re.fullmatch(r"[0-9]{1,3}", speaker):
                raise bad("invalid_speaker_id")
            start, end = times(
                row.get("start_time_seconds"), row.get("end_time_seconds"), duration
            )
            if start is None or start < last:
                raise bad("invalid_diarization")
            last = start
            normalized.append(
                {
                    "transcript": text_value(row.get("transcript"), 8000),
                    "start_time_seconds": start,
                    "end_time_seconds": end,
                    "speaker_id": speaker,
                }
            )
        result["diarized_transcript"] = {"entries": normalized}
    # The old parallel timing object is optional, but if supplied keep the
    # documented values exactly (not as word-level timestamps).
    legacy = body.get("timestamps")
    if legacy is not None:
        if not isinstance(legacy, dict):
            raise bad("invalid_provider_timestamps")
        a, b, c = (
            legacy.get(k) for k in ("words", "start_time_seconds", "end_time_seconds")
        )
        if (
            not all(isinstance(x, list) for x in (a, b, c))
            or not len(a) == len(b) == len(c)
            or len(a) > 60000
        ):
            raise bad("invalid_provider_timestamps")
        last = -1
        for word, start, end in zip(a, b, c):
            text_value(word, 8000)
            start, end = times(start, end, duration)
            if start is not None:
                if start < last:
                    raise bad("unordered_provider_timestamps")
                last = start
        result["timestamps"] = {
            "words": a,
            "start_time_seconds": b,
            "end_time_seconds": c,
        }
    if op.timestamp_granularity is not None or op.batch:
        result["timestamp_granularity"] = op.timestamp_granularity
        result["transport"] = "batch" if op.batch else "rest"
        result["audio_duration_seconds"] = duration
    return result
