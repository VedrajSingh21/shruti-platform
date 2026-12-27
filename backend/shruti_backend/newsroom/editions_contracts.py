"""Bounded editorial contracts for the shared translation/voice pipeline."""

from typing import Annotated, Literal

from pydantic import Field

from ..foundation.contracts import Id, Key, Strict
from .contracts import Key as SegmentKey
from .contracts import Locale, Sha


class Term(Strict):
    source: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)


class TranslationPlan(Strict):
    source_version: int = Field(ge=1)
    source_checksum: Sha
    languages: list[Locale] = Field(min_length=1, max_length=4)
    segment_keys: list[SegmentKey] | None = Field(
        default=None, min_length=1, max_length=20
    )
    model: Literal["sarvam-translate:v1", "mayura:v1"] = "sarvam-translate:v1"
    glossary: dict[Locale, list[Term]] = Field(default_factory=dict, max_length=4)


class Consent(Strict):
    idempotency_key: Key
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class Translate(TranslationPlan, Consent):
    pass


class EditionSegment(Strict):
    segment_key: SegmentKey
    text: str = Field(min_length=1, max_length=2500)
    bindings: dict[SegmentKey, Annotated[str, Field(min_length=1, max_length=250)]] = (
        Field(default_factory=dict, max_length=20)
    )


class EditionEdit(Strict):
    expected_version: int = Field(ge=1)
    segments: list[EditionSegment] = Field(min_length=1, max_length=20)
    glossary: list[Term] = Field(default_factory=list, max_length=30)


class EditionApprove(Strict):
    version: int = Field(ge=1)
    checksum: Sha
    confirms_translation_and_claim_fidelity: Literal[True]


class VoicePlan(Strict):
    version: int = Field(ge=1)
    checksum: Sha
    model: str = Field(min_length=1, max_length=64)
    voice: str = Field(min_length=1, max_length=100)
    pace: float = Field(default=1, ge=0.5, le=2, allow_inf_nan=False)
    pitch: float = Field(default=0, ge=-0.5, le=0.5, allow_inf_nan=False)
    loudness: float = Field(default=1, ge=0.1, le=2.5, allow_inf_nan=False)
    sample_rate: Literal[16000, 22050, 24000] = 16000


class Generate(VoicePlan, Consent):
    pass


class Verify(Consent):
    generation_id: Id


class ListenReview(Strict):
    generation_id: Id
    verification_id: Id
    transcript_checksum: Sha
    audio_checksum: Sha
    decision: Literal["approved", "needs_correction", "unresolved"]
    confirms_listened_to_exact_audio: Literal[True]
    confirms_claim_and_pronunciation_review: Literal[True]
    note: str = Field(min_length=1, max_length=1000)


class RiskDraft(Consent):
    version: int = Field(ge=1)
    checksum: Sha
    segment_key: SegmentKey
