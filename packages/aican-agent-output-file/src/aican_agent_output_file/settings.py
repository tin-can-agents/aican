from pathlib import Path
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


class FileSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "The output that appends what the agent says and does to a file."},
    )

    path: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] = Field(
        description=(
            "The file each message of the agent is appended to as it comes, one ACP message in JSON per line. It is "
            "made readable by you only, in a folder that must exist, and the bridge never deletes it nor "
            "what it holds."
        ),
    )
