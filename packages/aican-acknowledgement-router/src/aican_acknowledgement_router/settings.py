from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class RouterSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")


class Handed(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="ignore")

    sentences: dict[str, list[str]]
