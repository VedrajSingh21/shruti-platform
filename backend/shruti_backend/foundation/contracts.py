"""Strict operation-specific contracts, not arbitrary provider URLs or payloads."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .capabilities import registry

Id = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
Key = Annotated[str, Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WorkspaceInput(Strict):
    name: str = Field(min_length=1, max_length=100)


class ImportAudio(Strict):
    workspace_id: Id
    audio_id: Id
    rights_confirmed: Literal[True]


class TTS(Strict):
    operation: Literal["speech_generation"]
    model: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2500)
    language: str
    voice: str
    pace: float = Field(default=1, ge=0.5, le=2, allow_inf_nan=False)
    pitch: float = Field(default=0, ge=-0.5, le=0.5, allow_inf_nan=False)
    loudness: float = Field(default=1, ge=0.1, le=2.5, allow_inf_nan=False)
    sample_rate: Literal[16000, 22050, 24000] = 16000


class ASR(Strict):
    operation: Literal["speech_recognition"]
    model: Literal["saaras:v4"] = "saaras:v4"
    asset_id: Id
    language: str
    mode: Literal["verbatim", "transcribe", "translate", "translit", "codemix"] = (
        "verbatim"
    )

    timestamp_granularity: Literal["word", "segment"] | None = None
    batch: bool = False
    diarization: bool = False
    num_speakers: int | None = Field(default=None, ge=1, le=20)


class Translation(Strict):
    operation: Literal["translation"]
    model: Literal["sarvam-translate:v1", "mayura:v1"] = "sarvam-translate:v1"
    text: str = Field(min_length=1, max_length=2000)
    source_language: str
    target_language: str
    mode: Literal["formal"] = "formal"


class Document(Strict):
    operation: Literal["document_processing"]
    model: Literal["sarvam-vision-v1"] = "sarvam-vision-v1"
    asset_id: Id
    language: str
    content_type: Literal["printed", "handwritten", "mixed"] = "printed"


class Reasoning(Strict):
    operation: Literal["llm_reasoning"]
    model: Literal["sarvam-105b"] = "sarvam-105b"
    language: str
    text: str = Field(min_length=1, max_length=12000)
    max_tokens: int = Field(default=512, ge=64, le=1024)


Operation = Annotated[
    TTS | ASR | Translation | Document | Reasoning, Field(discriminator="operation")
]
OPERATION = TypeAdapter(Operation)


class Submit(Strict):
    workspace_id: Id
    idempotency_key: Key
    input: Operation
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


def validate_operation(settings, op):
    caps = registry(settings)[op.operation]["models"].get(op.model)
    if caps is None:
        raise ValueError("Model is not configured for this operation.")
    for attr in ("language", "source_language", "target_language"):
        language = getattr(op, attr, None)
        if language is not None and language not in caps["languages"]:
            raise ValueError("Language not supported by the configured adapter.")
    if isinstance(op, TTS) and (
        op.voice not in caps["voices"]
        or (
            caps.get("voice_languages")
            and caps["voice_languages"].get(op.voice) != op.language
        )
        or len(op.text) > caps["max_characters"]
        or op.sample_rate not in caps["sample_rates"]
        or not caps["pace"][0] <= op.pace <= caps["pace"][1]
        or not caps["pitch"][0] <= op.pitch <= caps["pitch"][1]
        or not caps["loudness"][0] <= op.loudness <= caps["loudness"][1]
    ):
        raise ValueError("Unsupported generation settings.")
    if isinstance(op, ASR):
        if op.timestamp_granularity == "word" and op.mode == "translate":
            raise ValueError("Word timestamps are not supported in translate mode.")
        if (
            op.diarization
            and not op.batch
            or op.num_speakers is not None
            and not op.diarization
        ):
            raise ValueError("Diarization and speaker count require the batch adapter.")
        if op.batch:
            from ..transcription.batch import batch_configured

            if not batch_configured(settings):
                raise ValueError(
                    "Batch transcription requires the verified storage host and separate free-credit confirmation."
                )
    if isinstance(op, Translation) and (
        len(op.text) > caps["max_characters"]
        or op.source_language == op.target_language
    ):
        raise ValueError("Translation length or language pair is invalid.")
    return caps
