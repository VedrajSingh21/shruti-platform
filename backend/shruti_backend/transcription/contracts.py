from typing import Literal

from pydantic import Field

from ..foundation.contracts import Id, Key, Strict

MAX_PARTS = 40
RATE = 16000
MAX_CUES = 12000
MAX_TEXT = 400000


class Plan(Strict):
    asset_id: Id
    language: str = Field(default="unknown", min_length=2, max_length=20)
    mode: Literal["transcribe", "verbatim", "codemix", "translit", "translate"] = (
        "transcribe"
    )
    timestamp_granularity: Literal["word", "segment"] | None = "segment"
    batch: bool = False
    diarization: bool = False
    num_speakers: int | None = Field(default=None, ge=1, le=20)


class Submit(Plan):
    idempotency_key: Key
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class Cue(Strict):
    text: str = Field(min_length=1, max_length=8000)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    speaker: str | None = Field(default=None, min_length=1, max_length=40)


class Edit(Strict):
    expected_version: int = Field(ge=1)
    kind: Literal["human_corrected", "translated"] = "human_corrected"
    title: str = Field(min_length=1, max_length=120)
    language: str | None = Field(default=None, min_length=2, max_length=20)
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    cues: list[Cue] = Field(default_factory=list, max_length=MAX_CUES)


class Rendition(Strict):
    expected_version: int = Field(ge=1)
    source_version: int = Field(ge=1)
    format: Literal["srt", "vtt"]


class Retry(Strict):
    idempotency_key: Key
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]
