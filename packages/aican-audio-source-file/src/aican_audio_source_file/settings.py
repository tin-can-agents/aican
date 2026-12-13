from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field


class FileSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "One audio file."},
    )

    path: Path = Field(
        strict=False,
        description="An audio file, in any format FFmpeg reads.",
    )
