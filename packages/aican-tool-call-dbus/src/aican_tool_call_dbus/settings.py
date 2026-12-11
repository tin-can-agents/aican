from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class DbusSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(
        default=5.0,
        description=(
            "Seconds an application on the session bus has to answer a call, and, once launched, to take its name."
        ),
    )
