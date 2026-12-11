from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class SetsidSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(default=5.0, description="Seconds setsid has to start the program.")
