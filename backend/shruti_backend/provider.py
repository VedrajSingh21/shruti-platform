"""Sarvam REST adapters. The restricted TTS model is supplied at runtime only."""

from __future__ import annotations

import base64
import binascii
import io
import json
import time
import wave
from dataclasses import dataclass
from typing import Any

import httpx

from .models import RunSettings

BASE = "https://api.sarvam.ai"


class ProviderError(RuntimeError):
    def __init__(
        self,
        stage: str,
        status: int | None = None,
        kind: str = "request_failed",
        *,
        retry_after: int | None = None,
        outcome_unknown: bool = False,
    ):
        self.stage = stage
        self.status = status
        self.kind = kind
        self.retry_after = retry_after
        self.outcome_unknown = outcome_unknown
        super().__init__(
            f"{stage}: {kind} (HTTP {status})"
            if status is not None
            else f"{stage}: {kind}"
        )


@dataclass(frozen=True)
class ProviderResult:
    request_id: str | None
    latency_ms: int
    warnings: list[str]
    usage: dict[str, Any] | None
    retry_after: int | None = None


class Sarvam:
    def __init__(self, key: str, transport: httpx.BaseTransport | None = None):
        if not key.strip():
            raise ValueError("Missing SARVAM_API_KEY")
        self.client = httpx.Client(
            base_url=BASE,
            headers={"api-subscription-key": key},
            timeout=httpx.Timeout(90, connect=15),
            follow_redirects=False,
            transport=transport,
            trust_env=False,
        )

    def close(self):
        self.client.close()

    def _call(
        self,
        stage: str,
        path: str,
        *,
        method="POST",
        expected=(200,),
        response_limit=None,
        **kwargs,
    ):
        start = time.monotonic()
        cap = response_limit or (46 * 1024 * 1024 if stage == "tts" else 1024 * 1024)
        try:
            with self.client.stream(method, path, **kwargs) as r:
                header = r.headers.get("Retry-After", "")
                retry_after = (
                    min(int(header), 3600)
                    if header.isascii() and header.isdigit() and len(header) <= 8
                    else None
                )
                if r.status_code not in expected:
                    kind = {
                        400: "invalid_request",
                        401: "authentication_failed",
                        402: "quota_exhausted",
                        403: "access_denied",
                        404: "provider_resource_not_found",
                        409: "provider_conflict",
                        413: "provider_input_too_large",
                        422: "model_access_or_validation",
                        429: "rate_limited",
                        503: "service_busy",
                        504: "timeout",
                    }.get(r.status_code, "request_failed")
                    raise ProviderError(
                        stage,
                        r.status_code,
                        kind,
                        retry_after=retry_after,
                        outcome_unknown=r.status_code >= 500 or r.status_code in (408,),
                    )
                chunks = bytearray()
                for chunk in r.iter_bytes(chunk_size=65536):
                    if len(chunks) + len(chunk) > cap:
                        raise ProviderError(
                            stage, kind="response_too_large", outcome_unknown=True
                        )
                    if time.monotonic() - start > 120:
                        raise ProviderError(stage, kind="timeout", outcome_unknown=True)
                    chunks.extend(chunk)
        except httpx.TimeoutException:
            raise ProviderError(stage, kind="timeout", outcome_unknown=True) from None
        except httpx.HTTPError:
            raise ProviderError(
                stage, kind="transport_error", outcome_unknown=True
            ) from None
        ms = int((time.monotonic() - start) * 1000)
        try:
            payload = json.loads(chunks)
        except (ValueError, UnicodeError):
            raise ProviderError(
                stage, kind="invalid_json", outcome_unknown=True
            ) from None
        if not isinstance(payload, dict):
            raise ProviderError(stage, kind="invalid_response", outcome_unknown=True)
        if payload.get("error") and method == "POST":
            raise ProviderError(
                stage, kind="provider_response_error", outcome_unknown=True
            )
        warnings = payload.get("warnings", [])
        return payload, ProviderResult(
            str(payload["request_id"]) if payload.get("request_id") else None,
            ms,
            [str(w)[:500] for w in warnings] if isinstance(warnings, list) else [],
            payload.get("usage") if isinstance(payload.get("usage"), dict) else None,
            retry_after,
        )

    def synthesize(
        self, text: str, settings: RunSettings
    ) -> tuple[bytes, ProviderResult]:
        if not 0 < len(text) <= 500:
            raise ValueError("Text must be 1–500 characters")
        # Explicit fixed settings. No default model, voice, retry, cache, or alternative provider.
        payload = {
            "text": text,
            "model": settings.model,
            "speaker": settings.speaker,
            "language_code": settings.language_code,
            "pace": float(settings.pace),
            "pitch": float(settings.pitch),
            "loudness": float(settings.loudness),
            "speech_sample_rate": settings.sample_rate,
            "output_audio_codec": settings.codec,
        }
        body, meta = self._call("tts", "/text-to-speech", json=payload)
        try:
            audio = body["audios"]
            if (
                not isinstance(audio, list)
                or len(audio) != 1
                or not isinstance(audio[0], str)
            ):
                raise ValueError("Expected exactly one encoded WAV")
            # Prevent materially oversized decoding; the decoded WAV is checked as well.
            if len(audio[0]) > 4 * ((32 * 1024 * 1024 + 2) // 3):
                raise ValueError("Encoded audio exceeds size limit")
            wav = base64.b64decode(audio[0], validate=True)
            wav_duration(wav)
        except (
            ValueError,
            KeyError,
            TypeError,
            binascii.Error,
            wave.Error,
            EOFError,
        ):
            raise ProviderError("tts", kind="invalid_audio") from None
        return wav, meta

    def transcribe(self, wav: bytes) -> tuple[str, ProviderResult]:
        if wav_duration(wav) > 30:
            raise ProviderError("asr", kind="clip_exceeds_30_seconds")
        body, meta = self._call(
            "asr",
            "/speech-to-text",
            files={"file": ("clip.wav", wav, "audio/wav")},
            data={"model": "saaras:v4", "mode": "verbatim", "language_code": "hi-IN"},
        )
        transcript = body.get("transcript")
        if not isinstance(transcript, str) or not transcript.strip():
            raise ProviderError("asr", kind="empty_transcript")
        return transcript, meta

    def propose_variants(
        self, sentence: str, assertions: list[dict[str, Any]], model: str
    ) -> tuple[list[dict[str, str]], ProviderResult]:
        """The configured chat model proposes candidate text only, never evaluates speech."""
        if not 0 < len(sentence) <= 500 or not model.strip():
            raise ValueError("invalid candidate input or missing model")
        prompt = (
            "You are proposing controlled synthetic Hindi text variants. Preserve every typed target role and value. "
            "Return only a JSON array of objects with representation and text keys. Choose from number_format, script, code_mix, abbreviation, punctuation, context. "
            "Do not invent real identifiers, personal data, dosage advice, or any additional claimed facts. One semantic-preserving intervention per variant; context may add a fictional distractor. "
            "Human review is required for every candidate. Baseline: "
            + sentence
            + ". Exact typed assertions: "
            + json.dumps(assertions, ensure_ascii=False)
        )
        body, meta = self._call(
            "llm",
            "/v2/chat/completions",
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 1200,
                "temperature": 0.2,
            },
        )
        try:
            result = json.loads(body["choices"][0]["message"]["content"])
            if not isinstance(result, list) or not 1 <= len(result) <= 6:
                raise ValueError()
            allowed = {
                "number_format",
                "script",
                "code_mix",
                "abbreviation",
                "punctuation",
                "context",
            }
            seen = set()
            for item in result:
                if (
                    not isinstance(item, dict)
                    or set(item) != {"representation", "text"}
                    or item["representation"] not in allowed
                    or item["representation"] in seen
                    or not isinstance(item["text"], str)
                    or not 0 < len(item["text"]) <= 500
                ):
                    raise ValueError()
                seen.add(item["representation"])
        except (ValueError, TypeError, KeyError, IndexError):
            raise ProviderError("llm", kind="invalid_candidate_json") from None
        return result, meta


def wav_duration(raw: bytes) -> float:
    if not raw or len(raw) > 32 * 1024 * 1024:
        raise ValueError("invalid audio size")
    with wave.open(io.BytesIO(raw), "rb") as f:
        if f.getframerate() <= 0 or f.getnframes() <= 0:
            raise ValueError("empty audio")
        frames = f.getnframes()
        frame_bytes = f.getnchannels() * f.getsampwidth()
        if (
            frames * frame_bytes > len(raw)
            or len(f.readframes(frames)) != frames * frame_bytes
        ):
            raise ValueError("Truncated WAV data")
        return frames / f.getframerate()
