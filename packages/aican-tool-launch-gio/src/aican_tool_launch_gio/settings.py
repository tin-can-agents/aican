from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class GioSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(default=5.0, description="Seconds gio has to hand the application its targets.")
