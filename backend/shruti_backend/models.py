from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ScreenStatus = Literal[
    "automated_pass",
    "suspected_mismatch",
    "unresolved_evaluation",
    "api_execution_error",
    "ambiguous_input",
]
HumanStatus = Literal[
    "human_verified_pass",
    "human_confirmed_speech_failure",
    "unresolved_evaluation",
    "ambiguous_input",
]


class Assertion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["currency", "date", "time", "identifier", "measurement", "acronym"]
    target_role: str
    expected: str
    unit: str | None = None
    anchors: list[str] = Field(min_length=1)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=1)
    approved_at: str = Field(min_length=1)
    independent_human: Literal[True]
    approved: Literal[True]
    sentence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Sentence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(pattern=r"^[A-Z0-9_-]{1,40}$")
    representation: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    text: str = Field(min_length=1, max_length=500)
    assertions: list[Assertion] = Field(min_length=1)
    review: Review | None = None
    synthetic: Literal[True] = True


class Result(BaseModel):
    assertion: Assertion
    observed: str | None
    status: ScreenStatus
    detail: str


class Screen(BaseModel):
    status: ScreenStatus
    results: list[Result]


class RunSettings(BaseModel):
    model: str = Field(min_length=1)
    speaker: str = Field(min_length=1)
    language_code: Literal["hi-IN"] = "hi-IN"
    pace: Decimal = Decimal("1.0")
    pitch: Decimal = Decimal("0")
    loudness: Decimal = Decimal("1.0")
    sample_rate: Literal[16000, 22050, 24000] = 16000
    codec: Literal["wav"] = "wav"
