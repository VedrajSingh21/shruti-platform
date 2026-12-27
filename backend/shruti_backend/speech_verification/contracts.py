from typing import Literal

from pydantic import Field

from ..foundation.contracts import Id, Key, Strict
from ..newsroom.contracts import Sha

Kind = Literal[
    "currency",
    "number",
    "date",
    "time",
    "percentage",
    "measurement",
    "identifier",
    "acronym",
    "name",
    "location",
    "organization",
    "quote",
    "statistic",
    "technical_term",
    "qualification",
    "other",
    "meaning",
]


class Claim(Strict):
    key: str = Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_-]*$")
    kind: Kind
    value: str = Field(min_length=1, max_length=250)
    binding: str = Field(min_length=1, max_length=250)
    unit: str | None = Field(default=None, max_length=30)


class Plan(Strict):
    generation_id: Id
    asset_id: Id
    story_id: Id | None = None
    variant_id: Id | None = None
    claims: list[Claim] = Field(default_factory=list, max_length=20)
    date_order: Literal["dmy", "mdy"] | None = None
    share_with_story_reviewers: bool = False
    transcript_id: Id | None = None


class Run(Plan):
    idempotency_key: Key
    plan_checksum: Sha
    confirms_exact_script_and_claims: Literal[True]
    permits_provider_processing: Literal[True] | None = None
    confirms_free_credits_and_no_billing: Literal[True] | None = None


class Review(Strict):
    finding_checksum: Sha
    audio_checksum: Sha
    transcript_checksum: Sha
    decision: Literal[
        "confirmed_speech_error",
        "dismissed_discrepancy",
        "no_speech_error_heard",
        "uncertain",
    ]
    listened_to_actual_audio: Literal[True]
    independent_listener: bool = False
    note: str = Field(min_length=1, max_length=1000)


class Suggest(Strict):
    text: str | None = Field(default=None, min_length=1, max_length=2500)
    bindings: dict[str, str] | None = None
    pace: float | None = Field(default=None, ge=0.5, le=2, allow_inf_nan=False)
    pitch: float | None = Field(default=None, ge=-0.5, le=0.5, allow_inf_nan=False)
    loudness: float | None = Field(default=None, ge=0.1, le=2.5, allow_inf_nan=False)
    note: str = Field(min_length=1, max_length=1000)


class Apply(Strict):
    correction_id: Id
    correction_checksum: Sha
    confirms_same_meaning_and_claims: Literal[True]


class Regenerate(Apply):
    idempotency_key: Key
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class Retest(Strict):
    correction_id: Id
    idempotency_key: Key
    plan_checksum: Sha | None = None
    permits_provider_processing: Literal[True] | None = None
    confirms_free_credits_and_no_billing: Literal[True] | None = None


class Invite(Strict):
    confirms_private_evidence_sharing: Literal[True]


class ClaimInvite(Strict):
    code: str = Field(min_length=20, max_length=100)


class Revoke(Strict):
    confirm: Literal[True]
