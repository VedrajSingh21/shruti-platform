"""Bounded controller inputs. No arbitrary media commands, paths or URLs."""

from typing import Literal

from pydantic import Field, model_validator

from ..foundation.contracts import Id, Strict
from ..newsroom.contracts import Sha

Operation = Literal[
    "trim",
    "split",
    "join",
    "gain",
    "loudness_normalize",
    "fade_in",
    "fade_out",
    "insert_silence",
    "shorten_silence",
    "extend_pause",
    "speed",
    "time_stretch",
    "breath_duration",
    "breath_gain",
    "replace_region",
]


class Edit(Strict):
    asset_id: Id
    operation: Operation
    start_ms: int = Field(default=0, ge=0)
    end_ms: int | None = Field(default=None, gt=0)
    parameter: float | None = Field(default=None, allow_inf_nan=False)
    crossfade_ms: int = Field(default=10, ge=0, le=1000)
    secondary_asset_id: Id | None = None
    listened_to_region: bool = False
    confirm_rights: Literal[True]
    disclose_edit: Literal[True]
    preview_part: Literal[0, 1] = 0
    preview_checksum: Sha | None = None

    @model_validator(mode="after")
    def validate_parameters(self):
        op = self.operation
        bounds = {
            "gain": (-36, 24),
            "breath_gain": (-36, 24),
            "loudness_normalize": (-30, -12),
            "insert_silence": (10, 30000),
            "shorten_silence": (0, 30000),
            "extend_pause": (10, 30000),
            "speed": (0.5, 2),
            "time_stretch": (0.5, 2),
            "breath_duration": (10, 10000),
        }
        if op in bounds:
            lo, hi = bounds[op]
            if self.parameter is None or not lo <= self.parameter <= hi:
                raise ValueError("Parameter outside the supported operation range.")
        elif self.parameter is not None:
            raise ValueError("This operation takes no numeric parameter.")
        if (self.secondary_asset_id is not None) != (op in ("join", "replace_region")):
            raise ValueError("Select a second recording only for join or replacement.")
        if self.secondary_asset_id == self.asset_id:
            raise ValueError("Select a distinct secondary recording.")
        if (
            op in ("breath_duration", "breath_gain", "shorten_silence", "extend_pause")
            and not self.listened_to_region
        ):
            raise ValueError("Listen to the selected region before modifying it.")
        return self


class Restore(Strict):
    version_id: Id
    confirm_rights: Literal[True]
    disclose_edit: Literal[True]
