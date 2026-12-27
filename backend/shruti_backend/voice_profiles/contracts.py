"""Explicit reference authorization and versioned production preferences."""

from typing import Literal

from pydantic import ConfigDict, Field, model_validator

from ..foundation.contracts import Id, Strict


class Create(Strict):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    language: str = Field(min_length=1, max_length=24)
    speaker_description: str = Field(min_length=1, max_length=500)
    purpose: str = Field(min_length=1, max_length=500)


class Edit(Create):
    expected_version: int = Field(ge=1)


class Reference(Strict):
    asset_id: Id
    language: str = Field(min_length=1, max_length=24)
    consent_documentation: str = Field(min_length=12, max_length=2000)
    recording_purpose: str = Field(min_length=1, max_length=500)
    quality_notes: str = Field(default="", max_length=500)
    pronunciation_preferences: str = Field(default="", max_length=2000)
    confirms_speaker_consent: Literal[True]
    transcript_id: Id | None = None
    transcript_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def pinned(self):
        if (self.transcript_id is None) != (self.transcript_version is None):
            raise ValueError("Pin transcript ID and version together.")
        if not self.consent_documentation.strip():
            raise ValueError("Document speaker consent.")
        return self


class Revoke(Strict):
    reason: str = Field(min_length=1, max_length=500)


class Preset(Strict):
    name: str = Field(min_length=1, max_length=120)
    style: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=64)
    language: str = Field(min_length=1, max_length=24)
    voice: str = Field(min_length=1, max_length=100)
    pace: float = Field(default=1, ge=0.5, le=2, allow_inf_nan=False)
    pitch: float = Field(default=0, ge=-0.5, le=0.5, allow_inf_nan=False)
    loudness: float = Field(default=1, ge=0.1, le=2.5, allow_inf_nan=False)
    sample_rate: Literal[16000, 22050, 24000] = 16000


class Compare(Strict):
    asset_id: Id
    reference_ids: list[Id] = Field(min_length=1, max_length=3)
