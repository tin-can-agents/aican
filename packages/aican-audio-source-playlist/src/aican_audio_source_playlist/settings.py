from pathlib import Path
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


class PlaylistSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "A playlist file, or a folder of them."},
    )

    path: Annotated[Path, AfterValidator(Path.expanduser)] = Field(
        strict=False,
        description=(
            "A playlist file, M3U, M3U8 or PLS, or a folder of them, each then named by its file, a leading `~` "
            "standing for the home directory. An entry is an audio file, whose path may start from the folder of its "
            "playlist, or an HTTP or HTTPS address."
        ),
    )
    timeout: Annotated[float, Field(gt=0.0)] = Field(
        default=10.0,
        strict=False,
        description="Seconds the opening of an HTTP entry, or any read from it, may take before it is given up.",
    )
