from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class McpSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(
        default=10.0,
        description="Seconds an MCP server has to start and to run the tool of an order.",
    )
