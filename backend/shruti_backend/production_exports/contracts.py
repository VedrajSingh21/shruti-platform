"""Strict transport inputs; never accept filesystem paths, commands or URLs."""

from typing import Literal
from pydantic import Field, model_validator

from ..foundation.contracts import Id, Strict
from ..newsroom.contracts import Sha

AudioFormat = Literal["original", "wav", "mp3", "flac", "ogg", "m4a"]
Format = Literal["original", "wav", "mp3", "flac", "ogg", "m4a", "txt", "json", "csv", "md", "srt", "vtt", "zip", "pdf"]

class Export(Strict):
    kind: Literal["audio", "transcript", "studio_script", "story", "comparison", "verification", "experiment", "edition", "release_report"]
    resource_id: Id
    format: Format
    version: int | None = Field(default=None, ge=0, le=500)
    generation_id: Id | None = None
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def valid(self):
        if (self.start_ms is None) != (self.end_ms is None):
            raise ValueError("Select both region boundaries.")
        if self.start_ms is not None and (
            self.kind not in ("audio", "edition") or self.format == "original" or self.start_ms >= self.end_ms
        ):
            raise ValueError("Region export requires positive duration and an encoded audio format.")
        if (self.kind == "edition") != (self.generation_id is not None):
            raise ValueError("Edition audio requires an exact generation ID.")
        allowed = {
            "audio": {"original", "wav", "mp3", "flac", "ogg", "m4a"},
            "edition": {"original", "wav", "mp3", "flac", "ogg", "m4a"},
            "transcript": {"txt", "json", "srt", "vtt", "csv", "pdf"},
            "studio_script": {"txt", "json", "md", "csv", "pdf"},
            "story": {"txt", "json", "md", "csv", "pdf"},
            "verification": {"json", "md", "csv", "pdf"},
            "comparison": {"json", "md", "csv", "pdf"},
            "experiment": {"json", "md", "csv", "pdf"},
            "release_report": {"pdf", "json", "md", "csv"},
        }
        if self.format not in allowed[self.kind]:
            raise ValueError("Unsupported resource and export format combination.")
        if self.version is not None and self.kind not in ("transcript", "studio_script", "story", "comparison"):
            raise ValueError("Versions only apply to supported versioned documents.")
        return self

class ReleasePlan(Strict):
    languages: list[str] | None = Field(default=None, min_length=1, max_length=16)

class Release(ReleasePlan):
    approval_checksum: Sha
    confirm: Literal[True]
