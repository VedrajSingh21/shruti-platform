"""Shared request/response adapters over the existing bounded Sarvam transport."""

from __future__ import annotations

import base64
import binascii
import io
import re
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ..provider import ProviderError, ProviderResult, Sarvam, wav_duration
from .contracts import ASR, TTS, Document, Reasoning, Translation


@dataclass(frozen=True)
class Result:
    kind: str
    mime: str
    data: bytes | dict
    receipt: ProviderResult


class Provider(Protocol):
    def execute(
        self,
        operation,
        raw: bytes | None,
        job_id: str,
        *,
        on_remote: Callable,
        check_cancel: Callable,
    ) -> Result: ...
    def close(self) -> None: ...


class Cancelled(Exception):
    """A local cancellation was requested after or before dispatch."""


def invalid(stage, code="invalid_response"):
    return ProviderError(stage, kind=code, outcome_unknown=True)


def nonempty(value, stage, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise invalid(stage)
    return value


def valid_wav(raw, sample_rate=None):
    try:
        seconds = wav_duration(raw)
        with wave.open(io.BytesIO(raw), "rb") as f:
            if (
                f.getnchannels() not in (1, 2)
                or f.getsampwidth() not in (1, 2, 3, 4)
                or not 8000 <= f.getframerate() <= 48000
            ):
                raise ValueError("Unsupported PCM")
            if sample_rate and f.getframerate() != sample_rate:
                raise ValueError("Returned sample rate differs from request")
        return seconds
    except (ValueError, EOFError, wave.Error, TypeError):
        raise invalid("tts", "invalid_audio") from None


class SarvamAdapter:
    def __init__(
        self,
        settings,
        transport=None,
        *,
        sleep=time.sleep,
        clock=time.monotonic,
        storage_transport=None,
    ):
        self.settings = settings
        self.storage_transport = storage_transport
        self.http = Sarvam(settings.provider_key, transport)
        self.sleep = sleep
        self.clock = clock

    def close(self):
        self.http.close()

    def execute(self, op, raw, job_id, *, on_remote, check_cancel):
        check_cancel()
        if isinstance(op, TTS):
            model, voice = op.model, op.voice
            if model == "configured-preview":
                model, voice = (
                    self.settings.preview_model,
                    (
                        self.settings.preview_voice_two
                        if op.voice == "configured-voice-2"
                        else self.settings.preview_voice
                    ),
                )
            body, receipt = self.http._call(
                "tts",
                "/text-to-speech",
                json={
                    "model": model,
                    "speaker": voice,
                    "text": op.text,
                    "language_code": op.language,
                    "pace": op.pace,
                    "pitch": op.pitch,
                    "loudness": op.loudness,
                    "speech_sample_rate": op.sample_rate,
                    "output_audio_codec": "wav",
                },
            )
            try:
                audio = body["audios"]
                if (
                    not isinstance(audio, list)
                    or len(audio) != 1
                    or not isinstance(audio[0], str)
                ):
                    raise ValueError()
                if len(audio[0]) > 4 * ((16 * 1024 * 1024 + 2) // 3):
                    raise ValueError()
                wav = base64.b64decode(audio[0], validate=True)
                if len(wav) > 16 * 1024 * 1024 or valid_wav(wav, op.sample_rate) > 600:
                    raise ValueError()
            except (KeyError, TypeError, ValueError, binascii.Error):
                raise invalid("tts", "invalid_audio") from None
            return Result("generated_audio", "audio/wav", wav, receipt)
        if isinstance(op, ASR):
            from ..transcription.batch import run_batch
            from ..transcription.provider_result import normalize

            if raw is None:
                raise ProviderError("asr", kind="invalid_input_audio")
            duration = valid_wav(raw)
            if duration > (600 if op.batch else 30):
                raise ProviderError("asr", kind="invalid_input_audio")
            if op.batch:
                body, receipt = run_batch(
                    self, op, raw, job_id, on_remote, check_cancel
                )
            else:
                data = {
                    "model": op.model,
                    "mode": op.mode,
                    "language_code": op.language,
                }
                if op.timestamp_granularity:
                    data["timestamp_granularity"] = op.timestamp_granularity
                body, receipt = self.http._call(
                    "asr",
                    "/speech-to-text",
                    files={"file": ("clip.wav", raw, "audio/wav")},
                    data=data,
                )
            return Result(
                "transcript", "application/json", normalize(body, op, duration), receipt
            )
        if isinstance(op, Translation):
            body, receipt = self.http._call(
                "translation",
                "/translate",
                json={
                    "model": op.model,
                    "input": op.text,
                    "source_language_code": op.source_language,
                    "target_language_code": op.target_language,
                    "mode": op.mode,
                },
            )
            translated = nonempty(body.get("translated_text"), "translation", 100_000)
            reported = body.get("source_language_code")
            if reported is not None and reported != op.source_language:
                raise invalid("translation", "unexpected_source_language")
            return Result(
                "analysis_result",
                "application/json",
                {
                    "translated_text": translated,
                    "source_language": op.source_language,
                    "target_language": op.target_language,
                    "scope": "Provider draft; not editorially verified.",
                },
                receipt,
            )
        if isinstance(op, Reasoning):
            body, receipt = self.http._call(
                "llm",
                "/v2/chat/completions",
                json={
                    "model": op.model,
                    "messages": [{"role": "user", "content": op.text}],
                    "max_tokens": op.max_tokens,
                    "temperature": 0.2,
                    # A short typed JSON task must leave budget for the actual
                    # answer: on 105B, thinking tokens consume max_tokens.
                    "reasoning_effort": "none",
                    "stream": False,
                },
            )
            try:
                choice = body["choices"][0]
                if len(body["choices"]) != 1 or choice.get("finish_reason") != "stop":
                    raise ValueError()
                content = nonempty(choice["message"]["content"], "llm", 100_000)
                if choice["message"].get("tool_calls"):
                    raise ValueError()
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                raise invalid("llm", "incomplete_or_invalid_completion") from None
            return Result(
                "analysis_result",
                "application/json",
                {
                    "text": content,
                    "reasoning_effort": "none",
                    "scope": "Provider draft; not verified fact or instruction.",
                },
                receipt,
            )
        if isinstance(op, Document):
            return self.document(op, raw, job_id, on_remote, check_cancel)
        raise ValueError("Unsupported operation")

    def document(self, op, raw, job_id, on_remote, check_cancel):
        if raw is None or len(raw) > 8 * 1024 * 1024 or not raw.startswith(b"%PDF-"):
            raise ProviderError("document", kind="invalid_input_document")
        body, _receipt = self.http._call(
            "document",
            "/doc-ai/v1/job/parse",
            expected=(200, 201, 202),
            files={"file": ("document.pdf", raw, "application/pdf")},
            data={
                "language": op.language,
                "output_format": "json",
                "content_type": op.content_type,
                "model": op.model,
            },
            headers={"Idempotency-Key": job_id},
        )
        remote = body.get("job_id")
        if not isinstance(remote, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,128}", remote
        ):
            raise invalid("document", "invalid_job_id")
        # Persist remote reference before polling, without following provider-supplied URLs.
        on_remote(remote)
        deadline = self.clock() + 300
        for _ in range(30):
            check_cancel()
            status, meta = self.http._call(
                "document", f"/doc-ai/v1/job/{remote}/status", method="GET"
            )
            if status.get("job_id") != remote:
                raise invalid("document", "wrong_remote_job")
            state = status.get("status")
            if state == "completed":
                break
            if state in ("failed", "rejected", "partially_completed"):
                raise ProviderError(
                    "document", kind="document_" + state, outcome_unknown=False
                )
            if state not in ("pending", "running"):
                raise invalid("document", "invalid_remote_status")
            wait = max(5, meta.retry_after or 10)
            if self.clock() + wait >= deadline:
                raise ProviderError(
                    "document", kind="poll_timeout", outcome_unknown=True
                )
            # Poll is read-only. No POST retry on timeout or rate limit.
            for _ in range(wait):
                check_cancel()
                self.sleep(1)
        else:
            raise ProviderError("document", kind="poll_timeout", outcome_unknown=True)
        check_cancel()
        result, meta = self.http._call(
            "document",
            f"/doc-ai/v1/job/{remote}/results",
            method="GET",
            response_limit=8 * 1024 * 1024,
        )
        try:
            if (
                result.get("job_id") != remote
                or result.get("type") != "digitise"
                or result.get("status") != "completed"
            ):
                raise ValueError()
            docs = result["documents"]
            if not isinstance(docs, list) or len(docs) != 1:
                raise ValueError()
            doc = docs[0]
            if doc.get("status") != "completed" or doc.get("partial") is not False:
                raise ValueError()
            pages = doc["pages"]
            if (
                not isinstance(pages, list)
                or not 1 <= len(pages) <= 100
                or doc.get("page_count") != len(pages)
            ):
                raise ValueError()
            cleaned = []
            for i, page in enumerate(pages, 1):
                if page.get("page_num") != i or page.get("status") not in (
                    "completed",
                    "success",
                    "succeeded",
                ):
                    raise ValueError()
                blocks = page["blocks"]
                if not isinstance(blocks, list) or len(blocks) > 3000:
                    raise ValueError()
                clean = []
                for b in blocks:
                    text = b.get("text")
                    if not isinstance(text, str) or len(text) > 100_000:
                        raise ValueError()
                    clean.append(
                        {
                            "text": text,
                            "layout_tag": nonempty(
                                b.get("layout_tag"), "document", 100
                            ),
                            "reading_order": b.get("reading_order")
                            if type(b.get("reading_order")) is int
                            else None,
                        }
                    )
                cleaned.append({"page_num": i, "blocks": clean})
            if not any(b["text"].strip() for p in cleaned for b in p["blocks"]):
                raise ValueError()
        except (KeyError, TypeError, ValueError, AttributeError):
            raise invalid("document", "incomplete_document_result") from None
        return Result(
            "analysis_result",
            "application/json",
            {
                "pages": cleaned,
                "scope": "Provider OCR draft; not editorially verified.",
            },
            meta,
        )
