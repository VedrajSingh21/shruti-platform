"""Bounded private Atlas input contracts."""
from pydantic import BaseModel, ConfigDict, Field, model_validator
from ..foundation.contracts import Id


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=4000)
    language: str = Field(default="", max_length=35)
    speech_type: str = Field(default="", max_length=80)
    license: str = Field(default="", max_length=500)
    consent: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=30)


class Create(Metadata):
    workspace_id: Id
    project_id: Id | None = None


class Update(Metadata):
    project_id: Id | None = None


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    asset_id: Id
    transcript_id: Id | None = None
    transcript_version: int | None = Field(default=None, ge=1)
    transcript_text: str = Field(default="", max_length=30000)
    language: str = Field(default="", max_length=35)
    speech_type: str = Field(default="", max_length=80)
    license: str = Field(default="", max_length=500)
    consent: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list,max_length=30)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    declared_duration_ms: int | None = Field(default=None, ge=1)
    declared_sample_rate: int | None = Field(default=None, ge=1)
    declared_channels: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_source(self):
        if bool(self.transcript_id) != bool(self.transcript_version):
            raise ValueError("Transcript ID and exact version are both required.")
        if self.transcript_id and self.transcript_text:
            raise ValueError("Choose a saved transcript version or manually entered text, not both.")
        if any(len(tag)>80 or not tag.strip() for tag in self.tags):
            raise ValueError("Tags must contain 1–80 characters.")
        return self


class FileBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Entry] = Field(min_length=1,max_length=100)
