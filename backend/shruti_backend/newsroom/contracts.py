"""Public editorial contracts with bounded input and explicit attestations."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Locale = Literal[
    "hi-IN",
    "en-IN",
    "mr-IN",
    "bn-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")]
Id = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
Sha = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Claim(Strict):
    key: Key
    kind: Literal[
        "number",
        "currency",
        "date",
        "time",
        "name",
        "location",
        "organization",
        "quote",
        "qualification",
        "other",
    ]
    value: str = Field(min_length=1, max_length=250)
    excerpt: str = Field(min_length=1, max_length=250)


class Segment(Strict):
    key: Key
    text: str = Field(min_length=1, max_length=2500)
    claims: list[Claim] = Field(default_factory=list, max_length=20)


class SourceInput(Strict):
    title: str = Field(min_length=1, max_length=200)
    segments: list[Segment] = Field(min_length=1, max_length=20)
    rights_confirmed: Literal[True]


class StoryInput(SourceInput):
    source_language: Locale
    target_languages: list[Locale] = Field(min_length=1, max_length=4)


class RevisionInput(SourceInput):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)
    invalidate_all: bool = False


class ApproveSource(Strict):
    version: int = Field(ge=1)
    checksum: Sha
    confirms_approved_source_and_claims: Literal[True]


class ClaimCandidates(Strict):
    text: str = Field(min_length=1, max_length=2500)


class Delivery(Strict):
    voice_label: str = Field(default="Unconfigured voice", min_length=1, max_length=80)
    pace: float = Field(default=1, ge=0.5, le=2, allow_inf_nan=False)
    style: Literal["neutral", "news_narration", "conversational"] = "news_narration"
    pronunciation_notes: dict[
        Annotated[str, Field(min_length=1, max_length=80)],
        Annotated[str, Field(min_length=1, max_length=120)],
    ] = Field(default_factory=dict, max_length=20)


class ScriptInput(Strict):
    source_version: int = Field(ge=1)
    segment_key: Key
    language: Locale
    expected_previous_version: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=2500)
    bindings: dict[Key, Annotated[str, Field(min_length=1, max_length=250)]] = Field(
        max_length=20
    )
    delivery: Delivery = Field(default_factory=Delivery)


class ApproveScript(Strict):
    checksum: Sha
    confirms_translation_and_claim_fidelity: Literal[True]


class GenerationDraft(Strict):
    script_checksum: Sha
    confirm_draft_only: Literal[True]


class AttachAudio(Strict):
    sample_id: Id
    script_checksum: Sha
    source_kind: Literal["synthetic_narration", "human_narration"]
    rights_confirmed: Literal[True]
    allow_story_members: Literal[True]
    generation_draft_id: Id | None = None
    confirms_modification_disclosure: bool = False


class TranscriptInput(Strict):
    transcript: str = Field(min_length=1, max_length=5000)
    provenance: Literal["manual", "imported_asr"]
    audio_digest: Sha


class AudioReview(Strict):
    screen_id: Id
    script_checksum: Sha
    audio_digest: Sha
    decision: Literal["approved", "needs_correction", "unresolved"]
    listened: Literal[True]
    confirmed_claim_keys: list[Key] = Field(default_factory=list, max_length=20)
    editorial_fidelity_confirmed: bool = False
    disclosure_confirmed: bool = False
    note: str = Field(default="", max_length=1000)


class InviteInput(Strict):
    role: Literal["editor", "reviewer"]
    confirms_private_story_access: Literal[True]


class ClaimInvite(Strict):
    code: str = Field(min_length=20, max_length=100)


class Confirm(Strict):
    confirm: Literal[True]


class ReleaseInput(Strict):
    approval_checksum: Sha
    confirm: Literal[True]


class ApplyCorrection(Strict):
    language: Locale
    approval_checksum: Sha
    confirm_local_draft_only: Literal[True]
