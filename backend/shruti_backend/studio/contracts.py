"""Studio's deliberately bounded, explicit production contracts."""

from typing import Annotated, Literal

from pydantic import Field

from ..foundation.contracts import Id, Key, Strict

MAX_PARAGRAPHS = 100
MAX_SCRIPT_CHARS = 30000
MAX_REQUESTS = 20


class Segment(Strict):
    text: str = Field(min_length=1, max_length=MAX_SCRIPT_CHARS)
    language: str = Field(min_length=1, max_length=20)
    voice: str = Field(min_length=1, max_length=100)
    pace: float = Field(default=1, ge=0.5, le=2, allow_inf_nan=False)
    pitch: float = Field(default=0, ge=-0.5, le=0.5, allow_inf_nan=False)
    loudness: float = Field(default=1, ge=0.1, le=2.5, allow_inf_nan=False)


class GlossaryEntry(Strict):
    term: str = Field(min_length=1, max_length=120)
    spoken: str = Field(min_length=1, max_length=200)


class Draft(Strict):
    title: str = Field(min_length=1, max_length=120)
    model: str = Field(min_length=1, max_length=64)
    sample_rate: Literal[16000, 22050, 24000] = 16000
    segments: list[Segment] = Field(min_length=1, max_length=MAX_PARAGRAPHS)
    glossary: list[GlossaryEntry] = Field(default_factory=list, max_length=100)


class Create(Draft):
    workspace_id: Id


class Edit(Draft):
    expected_version: int = Field(ge=1)


class Plan(Strict):
    script_id: Id
    version: int = Field(ge=1)
    positions: list[Annotated[int, Field(ge=0, lt=MAX_PARAGRAPHS)]] | None = Field(
        default=None, min_length=1, max_length=MAX_PARAGRAPHS
    )
    voice_override: str | None = Field(default=None, min_length=1, max_length=100)


class Generate(Plan):
    idempotency_key: Key
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class Batch(Generate):
    voices: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        min_length=2, max_length=3
    )


class Regenerate(Strict):
    generation_id: Id
    positions: list[Annotated[int, Field(ge=0, lt=MAX_PARAGRAPHS)]] = Field(
        min_length=1, max_length=MAX_PARAGRAPHS
    )
    voice_override: str | None = Field(default=None, min_length=1, max_length=100)
    idempotency_key: Key
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]
