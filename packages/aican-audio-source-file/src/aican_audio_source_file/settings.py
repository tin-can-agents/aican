from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from pydantic.config import JsonDict

DEFAULT_TRACK: Final = Path(str(files("aican_audio_source_file").joinpath("resources", "a-cup-of-tea.mp3")))


def _without_default(schema: JsonDict) -> None:
    _ = schema.pop("default", None)


class FileSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "One audio file."},
    )

    path: Path = Field(
        default=DEFAULT_TRACK,
        strict=False,
        json_schema_extra=_without_default,
        description=(
            'An audio file, in any format FFmpeg reads. By default, the file "A cup of tea" by TAD, '
            "CC0, shipped with this package."
        ),
    )
