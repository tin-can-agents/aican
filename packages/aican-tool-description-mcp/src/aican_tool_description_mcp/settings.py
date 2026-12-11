from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class McpSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(default=10.0, description="Seconds the MCP server has to start and list its tools.")


class McpServer(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    command: str = Field(description="The program of the tool's MCP server, run on stdio.")
    args: tuple[str, ...] = Field(default=(), description="Its arguments.")


class McpKeys(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    mcp: McpServer = Field(description="The tool's MCP server on stdio, as in an MCP client's configuration.")
