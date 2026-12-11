from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class ArgvSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(
        default=10.0,
        description="Seconds a program has to end, after which it is killed and the order has failed.",
    )
