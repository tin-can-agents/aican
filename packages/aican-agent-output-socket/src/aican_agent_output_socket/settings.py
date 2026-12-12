from pathlib import Path
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


class SocketSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": (
                "The output that streams what the agent says and does to the programs that connect to a Unix socket."
            )
        },
    )

    path: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] | None = Field(
        default=None,
        description=(
            "The Unix socket your own programs connect to. Each gets the current conversation from its start, then "
            "every message of the agent as it comes, one ACP message in JSON per line; it may ask for an earlier one. "
            "Only your account can connect, and nothing is open to the network. By default, "
            "`aican/agent-output.sock` in the user's runtime directory, `$XDG_RUNTIME_DIR`."
        ),
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/agent-output.sock"},
    )
