"""Public, bounded research-agent contract. No free-form code or shell tools."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

VERSION = "shruti-research-agent-v1"
MAX_STEPS = 10
GOALS = (
    "workspace_audit",
    "validate_dataset",
    "inspect_recording",
    "compare_recordings",
    "measure_variability",
    "screen_transcript",
    "review_evidence",
    "next_experiment",
    "prepare_pair",
)
Goal = Literal[
    "workspace_audit",
    "validate_dataset",
    "inspect_recording",
    "compare_recordings",
    "measure_variability",
    "screen_transcript",
    "review_evidence",
    "next_experiment",
    "prepare_pair",
]
DOMAIN = {
    "workspace_audit": (
        "audit workspace",
        "audit my workspace",
        "workspace audit",
        "check workspace",
        "workspace readiness",
        "workspace health",
    ),
    "validate_dataset": (
        "validate dataset",
        "validate my dataset",
        "dataset integrity",
        "check dataset",
        "audit dataset",
    ),
    "inspect_recording": (
        "inspect recording",
        "inspect audio",
        "analyze recording",
        "analyse recording",
        "analyze audio",
        "voice anatomy",
        "signal analysis",
    ),
    "compare_recordings": (
        "compare recordings",
        "compare audio",
        "compare two",
        "comparison lab",
        "compare samples",
    ),
    "measure_variability": (
        "measure variability",
        "repeat variability",
        "stress recordings",
        "repeated recordings",
        "breath variability",
    ),
    "screen_transcript": (
        "screen transcript",
        "check transcript",
        "critical values",
        "written transcript",
    ),
    "review_evidence": (
        "review evidence",
        "research evidence",
        "review results",
        "confirmation status",
        "listening results",
    ),
    "next_experiment": (
        "next experiment",
        "next step",
        "what should i do",
        "plan research",
        "research readiness",
    ),
    "prepare_pair": (
        "prepare pair",
        "prepare a pair",
        "draft pair",
        "generate draft",
        "create draft",
        "prepare benchmark",
    ),
}
DESCRIPTIONS = {
    "workspace_audit": "Audit account-owned datasets, recordings and research readiness.",
    "validate_dataset": "Check actual stored PCM bytes, checksums and versioned metadata.",
    "inspect_recording": "Inspect measured acoustics and rerun Shruti Signal on one saved WAV.",
    "compare_recordings": "Compare two distinct saved recordings, with integrity and condition checks.",
    "measure_variability": "Measure descriptive variation across 2–32 selected recordings.",
    "screen_transcript": "Run a typed text-only check on a fictional transcript and selected case.",
    "review_evidence": "Summarize actual research ledger, human attestations and ASR controls.",
    "next_experiment": "Determine the next high-value, evidence-supported research step.",
    "prepare_pair": "Choose a controlled draft variant; optionally save only after exact approval.",
}


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    goal: Goal | None = None
    task: str | None = Field(default=None, min_length=1, max_length=240)
    dataset_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    sample_ids: list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]] = Field(
        default_factory=list, max_length=32
    )
    case_id: str | None = Field(default=None, pattern=r"^[A-Z0-9_-]{1,40}$")
    representation: str | None = Field(default=None, pattern=r"^[a-z0-9_-]{1,40}$")
    transcript: str | None = Field(default=None, max_length=500)
    fictional_only: bool = False
    max_steps: int = Field(default=8, ge=2, le=MAX_STEPS)


class ApplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_checksum: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    confirm: Literal[True]


def route(request: RunInput) -> tuple[str | None, list[str]]:
    if request.goal:
        return request.goal, []
    text = " ".join((request.task or "").casefold().split())
    # Normalize common conversational fillers without pretending to be an LLM.
    normalized = " ".join(
        word
        for word in text.split()
        if word
        not in {"the", "my", "our", "this", "that", "please", "a", "an", "saved"}
    )

    matches = [
        goal
        for goal, phrases in DOMAIN.items()
        if any(p in text or p in normalized for p in phrases)
    ]
    return (matches[0], []) if len(matches) == 1 else (None, matches or list(GOALS))
