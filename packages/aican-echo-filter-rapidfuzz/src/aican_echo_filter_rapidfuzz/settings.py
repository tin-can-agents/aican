from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class RapidfuzzSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")


class Handed(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    window: float
    fewest_words: int
    likeness: float
