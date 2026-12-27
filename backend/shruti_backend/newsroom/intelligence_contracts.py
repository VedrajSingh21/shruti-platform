"""Strict source-linked candidate/draft/provider contracts."""

from typing import Annotated, Literal

from pydantic import Field

from .contracts import Key, Sha, Strict

ClaimType = Literal[
    "person",
    "organization",
    "location",
    "date",
    "time",
    "currency",
    "percentage",
    "statistic",
    "measurement",
    "quotation",
    "acronym",
    "technical_term",
    "pronunciation",
    "number",
    "other",
]
Purpose = Literal[
    "claims",
    "summary",
    "narration",
    "headlines",
    "bulletin",
    "pronunciation",
    "ambiguity",
]


class PinnedSource(Strict):
    source_version: int = Field(ge=1)
    source_checksum: Sha


class ExtractRequest(PinnedSource):
    segment_key: Key | None = None


class Candidate(Strict):
    kind: ClaimType
    excerpt: str = Field(min_length=1, max_length=250)
    normalized: str = Field(min_length=1, max_length=250)
    unit: str | None = Field(default=None, max_length=60)
    # Optional explicit offset resolves repeating excerpts; no fabricated span.
    start: int | None = Field(default=None, ge=0, le=2500)
    pronunciation: str | None = Field(default=None, max_length=120)
    ambiguity: str | None = Field(default=None, max_length=200)


class ManualCandidate(PinnedSource):
    segment_key: Key
    candidate: Candidate


class ReviewClaim(Strict):
    expected_review_version: int = Field(ge=0)
    decision: Literal["accepted", "rejected", "corrected"]
    criticality: Literal["critical", "optional"] = "critical"
    note: str = Field(default="", max_length=500)
    correction: Candidate | None = None
    preferred_pronunciation: str | None = Field(default=None, max_length=120)


class ApplyClaims(PinnedSource):
    claim_ids: list[Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]] = Field(
        min_length=1, max_length=100
    )
    confirms_editorial_review: Literal[True]


class JobPlan(PinnedSource):
    segment_key: Key
    purpose: Purpose


class JobRequest(JobPlan):
    workspace_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    plan_checksum: Sha
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class ProviderClaims(Strict):
    claims: list[Candidate] = Field(max_length=10)


class Evidence(Strict):
    excerpt: str = Field(min_length=1, max_length=250)
    start: int | None = Field(default=None, ge=0, le=2500)


class ProviderDraft(Strict):
    text: str = Field(min_length=1, max_length=2500)
    evidence: list[Evidence] = Field(min_length=1, max_length=12)


class ReviseDraft(Strict):
    expected_version: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=2500)
    evidence: list[Evidence] = Field(min_length=1, max_length=12)


class ApproveDraft(Strict):
    version: int = Field(ge=1)
    checksum: Sha
    confirms_editorial_review: Literal[True]
