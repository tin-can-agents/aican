from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, PositiveInt


class ArgcompleteSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(default=5.0, description="Seconds each completion request may take.")
    depth: Annotated[int, Field(ge=1, le=3)] = Field(
        default=2, description="How many levels of subcommands are asked for."
    )
    largest: PositiveInt = Field(default=500, description="The most commands kept.")
