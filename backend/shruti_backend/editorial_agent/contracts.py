"""Typed allowlist. Proposed tool arguments cannot convey approval or credentials."""

from typing import Literal

from pydantic import Field, model_validator

from ..comparison_lab.contracts import Run as Comparison
from ..foundation.contracts import Id, Strict
from ..newsroom.editions_contracts import VoicePlan
from ..speech_verification.contracts import Plan as VerificationPlan
from ..speech_verification.contracts import Suggest
from ..studio.contracts import Plan as StudioPlan
from ..transcription.contracts import Plan as ASRPlan
from ..voice_anatomy.api import AnalysisRequest

Tool = Literal[
    "get_story",
    "analyze_story",
    "extract_claims",
    "find_audio_assets",
    "find_datasets",
    "translate_script",
    "generate_voice",
    "transcribe_audio",
    "inspect_audio",
    "compare_voices",
    "verify_script",
    "suggest_correction",
    "run_regression",
    "create_experiment",
    "prepare_report",
    "create_release_draft",
    "get_job_status",
    "plan_with_sarvam",
    "materialize_edition",
]


class OpenSession(Strict):
    workspace_id: Id | None = None
    story_id: Id | None = None
    title: str = Field(default="Editorial assistant", min_length=1, max_length=100)

    @model_validator(mode="after")
    def scope(self):
        if not self.workspace_id and not self.story_id:
            raise ValueError("Choose an owned workspace or story.")
        return self


class Empty(Strict):
    pass


class ScopedSearch(Strict):
    query: str = Field(default="", max_length=120)
    limit: int = Field(default=25, ge=1, le=50)


class Extract(Strict):
    segment_key: str | None = Field(default=None, max_length=40)


class Translate(Strict):
    languages: list[str] = Field(min_length=1, max_length=4)
    segment_keys: list[str] | None = Field(default=None, max_length=20)
    model: Literal["sarvam-translate:v1", "mayura:v1"] = "sarvam-translate:v1"


class EditionVoice(VoicePlan):
    edition_id: Id


class EditionVerification(Strict):
    edition_id: Id
    generation_id: Id


class StudioVoice(StudioPlan):
    pass


class Correction(Suggest):
    finding_id: Id


class Experiment(Strict):
    analysis_id: Id
    title: str = Field(min_length=1, max_length=100)


class Report(Strict):
    kind: Literal["verification", "comparison", "anatomy", "edition"]
    resource_id: Id


class Release(Strict):
    languages: list[str] | None = Field(default=None, min_length=1, max_length=4)


class Job(Strict):
    kind: Literal[
        "provider",
        "generation",
        "transcription",
        "verification",
        "edition",
        "intelligence",
        "regression",
    ]
    id: Id


class Intelligence(Strict):
    segment_key: str | None = Field(default=None, max_length=40)
    method: Literal["local", "sarvam"] = "local"


class Regression(Strict):
    suite_id: Id
    case_ids: list[str] | None = Field(default=None, min_length=1, max_length=30)
    pair_keys: list[str] | None = Field(default=None, min_length=1, max_length=20)
    phase: Literal["screening", "confirmation"] = "screening"
    repeat_count: int = Field(default=1, ge=1, le=5)
    prior_run_id: Id | None = None
    concurrency: int = Field(default=1, ge=1, le=3)
    max_asr_parts_per_trial: int = Field(default=1, ge=1, le=40)


class PlanWithSarvam(Strict):
    language: str = Field(default="en-IN", max_length=20)


class MaterializeEdition(Strict):
    edition_id: Id


class Call(Strict):
    tool: Tool
    arguments: dict = Field(default_factory=dict, max_length=30)


class Message(Strict):
    instruction: str = Field(min_length=1, max_length=3000)
    calls: list[Call] = Field(default_factory=list, max_length=5)
    planner: Literal["local", "sarvam"] = "local"

    @model_validator(mode="after")
    def explicit(self):
        if self.calls and self.planner == "sarvam":
            raise ValueError(
                "Choose explicit typed calls or provider planning, not both."
            )
        return self


class Approve(Strict):
    approval_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirms_exact_operation: Literal[True]
    permits_provider_processing: bool = False
    confirms_free_credits_and_no_billing: bool = False


ARGUMENTS = {
    "get_story": Empty,
    "analyze_story": Intelligence,
    "extract_claims": Extract,
    "find_audio_assets": ScopedSearch,
    "find_datasets": ScopedSearch,
    "translate_script": Translate,
    "transcribe_audio": ASRPlan,
    "inspect_audio": AnalysisRequest,
    "compare_voices": Comparison,
    "verify_script": VerificationPlan,
    "suggest_correction": Correction,
    "run_regression": Regression,
    "create_experiment": Experiment,
    "prepare_report": Report,
    "create_release_draft": Release,
    "get_job_status": Job,
    "plan_with_sarvam": PlanWithSarvam,
    "materialize_edition": MaterializeEdition,
}


def args(call):
    if call.tool == "verify_script" and "edition_id" in call.arguments:
        return EditionVerification.model_validate(call.arguments)
    if call.tool == "generate_voice":
        return (
            EditionVoice if "edition_id" in call.arguments else StudioVoice
        ).model_validate(call.arguments)
    return ARGUMENTS[call.tool].model_validate(call.arguments)


def catalogs():
    table = {name: cls.model_json_schema() for name, cls in ARGUMENTS.items()}
    table["generate_voice"] = {
        "oneOf": [StudioVoice.model_json_schema(), EditionVoice.model_json_schema()]
    }
    table["verify_script"] = {
        "oneOf": [
            VerificationPlan.model_json_schema(),
            EditionVerification.model_json_schema(),
        ]
    }
    return table


class Cancel(Strict):
    job_id: Id | None = None
    confirms_cancel_exact_linked_job: bool = False
