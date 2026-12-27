"""Bounded user-designed speech comparisons; no model ids from private configuration."""
from typing import Literal

from pydantic import Field, model_validator
from ..foundation.contracts import Id, Strict
from ..newsroom.contracts import Sha
from ..speech_verification.contracts import Kind

Category = Literal["number_format","script","code_mix","abbreviation","punctuation","context","currency","date","name","identifier","measurement","long_form","expressive_settings"]


class Expected(Strict):
    key: str = Field(min_length=1,max_length=40,pattern=r"^[a-z][a-z0-9_-]*$")
    kind: Kind
    value: str = Field(min_length=1,max_length=250)
    unit: str | None = Field(default=None,max_length=30)


class Expression(Strict):
    pace: float = Field(default=1,ge=.5,le=2,allow_inf_nan=False)
    pitch: float = Field(default=0,ge=-.5,le=.5,allow_inf_nan=False)
    loudness: float = Field(default=1,ge=.1,le=2.5,allow_inf_nan=False)


class Condition(Strict):
    text: str = Field(min_length=1,max_length=30000)
    bindings: dict[str,str] = Field(default_factory=dict,max_length=20)
    expression: Expression = Field(default_factory=Expression)


class Variant(Condition):
    label: str = Field(min_length=1,max_length=80)
    category: Category
    applicable: bool = True
    reason: str = Field(default="",max_length=500)


class Control(Strict):
    asset_id: Id
    condition: Condition
    known_verdict: Literal["correct","incorrect"]
    known_spoken_values: str = Field(min_length=1,max_length=1000)
    attests_independent_known_truth: Literal[True]


class Case(Strict):
    key: str = Field(min_length=1,max_length=40,pattern=r"^[A-Za-z0-9_-]+$")
    expected: list[Expected] = Field(min_length=1,max_length=20)
    baseline: Condition
    variants: list[Variant] = Field(min_length=1,max_length=12)
    controls: list[Control] = Field(default_factory=list,max_length=4)
    date_order: Literal["dmy","mdy"] | None = None

    @model_validator(mode="after")
    def validate_case(self):
        keys={x.key for x in self.expected}
        if len(keys)!=len(self.expected):
            raise ValueError("Expected keys must be distinct.")
        if len({v.label for v in self.variants})!=len(self.variants):
            raise ValueError("Variant labels must be distinct.")
        for x in [self.baseline,*[v for v in self.variants if v.applicable],*[v.condition for v in self.controls]]:
            if set(x.bindings)!=keys or any(not b.strip() or len(b)>250 or b not in x.text for b in x.bindings.values()):
                raise ValueError("Pin an exact script binding for every expected claim.")
        for v in self.variants:
            if not v.applicable:
                if not v.reason.strip():
                    raise ValueError("Explain inapplicable variants.")
                continue
            diffs=sum(getattr(v.expression,k)!=getattr(self.baseline.expression,k) for k in ("pace","pitch","loudness"))
            if v.category=="expressive_settings":
                if v.text!=self.baseline.text or v.bindings!=self.baseline.bindings or diffs!=1:
                    raise ValueError("Expressive settings must change exactly one numeric control, preserving text.")
            elif v.expression!=self.baseline.expression or v.text==self.baseline.text:
                raise ValueError("Text variants must change text, not settings.")
        return self


class Suite(Strict):
    workspace_id: Id
    title: str = Field(min_length=1,max_length=120)
    model: str = Field(min_length=1,max_length=64)
    language: str = Field(min_length=1,max_length=24)
    voices: list[str] = Field(min_length=1,max_length=3)
    sample_rate: Literal[16000,22050,24000] = 16000
    cases: list[Case] = Field(min_length=1,max_length=30)


class Pilot(Strict):
    workspace_id: Id
    title: str = Field(default="Synthetic pilot draft",min_length=1,max_length=120)
    model: str
    voice: str
    case_ids: list[str] = Field(min_length=1,max_length=10)


class CSVImport(Strict):
    workspace_id: Id
    title: str = Field(min_length=1,max_length=120)
    model: str = Field(min_length=1,max_length=64)
    language: str
    voices: list[str] = Field(min_length=1,max_length=3)
    csv_text: str = Field(min_length=1,max_length=250000)
    sample_rate: Literal[16000,22050,24000] = 16000


class Plan(Strict):
    case_ids: list[str] | None = Field(default=None,min_length=1,max_length=30)
    phase: Literal["screening","confirmation"] = "screening"
    repeat_count: int = Field(default=1,ge=1,le=5)
    prior_run_id: Id | None = None
    pair_keys: list[str] | None = Field(default=None,min_length=1,max_length=20)
    concurrency: int = Field(default=1,ge=1,le=3)
    max_asr_parts_per_trial: int = Field(default=1,ge=1,le=40)
    supervised: bool = False


class Approval(Strict):
    manifest_checksum: Sha
    max_requests: int = Field(ge=1,le=100)
    confirms_same_meaning: Literal[True]
    confirms_independent_fluent_text_review: Literal[True]
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class StepApproval(Strict):
    manifest_checksum: Sha
    step_checksum: Sha
    confirms_prior_usage_reconciled: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]
    permits_provider_processing: Literal[True]


class Review(Strict):
    evidence_sha: Sha
    verdict: Literal["correct","incorrect","uncertain"]
    note: str = Field(min_length=1,max_length=2000)
    listened_to_actual_audio: Literal[True]
    independently_listened: bool


class Correction(Strict):
    pair_key: str = Field(min_length=3,max_length=120)
    corrected: Variant
    title: str = Field(min_length=1,max_length=120)
    note: str = Field(min_length=1,max_length=1000)
    confirms_same_meaning: Literal[True]


class AcousticPair(Strict):
    pair_key: str = Field(min_length=3,max_length=120)
    repeat: int = Field(default=1,ge=1,le=5)
