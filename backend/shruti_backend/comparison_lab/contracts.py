"""Bounded explicit comparison inputs, human observations and audition requests."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Input(Strict):
    asset_id: Id
    transcript_id: Id | None = None
    transcript_version: int | None = Field(default=None, ge=1, le=500)
    profile_id: Id | None = None

    @model_validator(mode="after")
    def exact_version(self):
        if (self.transcript_id is None) != (self.transcript_version is None):
            raise ValueError("Pin both transcript ID and exact version, or neither.")
        return self


class Run(Strict):
    inputs: list[Input] = Field(min_length=2, max_length=4)
    mode: Literal[
        "ai_ai",
        "human_ai",
        "original_edited",
        "baseline_variant",
        "before_after",
        "same_script",
        "language_editions",
        "other",
    ]
    title: str = Field(default="Voice comparison", min_length=1, max_length=120)
    same_text_confirmed: bool = False
    notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def distinct(self):
        if len({r.asset_id for r in self.inputs}) != len(self.inputs):
            raise ValueError("Choose distinct exact audio assets.")
        if self.same_text_confirmed and self.mode == "language_editions":
            raise ValueError(
                "Language edition recordings must not use positional same-text alignment."
            )
        return self


class Annotation(Strict):
    asset_id: Id
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=1000)


Rating = Annotated[int, Field(ge=1, le=5, strict=True)]


class Ratings(Strict):
    clarity: Rating
    pronunciation: Rating
    naturalness: Rating
    listening_comfort: Rating
    editorial_suitability: Rating


class Review(Strict):
    asset_ids: list[Id] = Field(min_length=2, max_length=4)
    ratings: dict[Id, Ratings]
    preferred_asset_id: Id | None = None
    notes: str = Field(default="", max_length=2000)
    confirms_actual_listening: Literal[True]


class Loudness(Strict):
    confirms_processed_audition: Literal[True]


class ProfileImport(Strict):
    sample_id: Id
    workspace_id: Id
    rights_confirmed: Literal[True]


class BlindInvite(Strict):
    asset_ids: list[Id] = Field(min_length=2, max_length=2)
    playback: Literal["analysis", "loudness_matched"] = "analysis"
    confirms_rights_to_share: Literal[True]

    @model_validator(mode="after")
    def distinct_pair(self):
        if len(set(self.asset_ids)) != 2:
            raise ValueError("Select two distinct actual recordings.")
        return self


class BlindClaim(Strict):
    code: str = Field(min_length=20,max_length=100)
    accepts_private_audio: Literal[True]


class BlindReview(Strict):
    ratings: dict[Literal["A","B"], Ratings]
    preferred_clip: Literal["A","B","equal","uncertain"]
    notes: str = Field(min_length=1,max_length=3000)
    confirms_actual_listening: Literal[True]
    attests_independence: Literal[True]
    saw_source_mapping_early: bool
