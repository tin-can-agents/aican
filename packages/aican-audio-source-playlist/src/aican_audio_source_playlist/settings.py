from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Final

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from pydantic.config import JsonDict

DEFAULT_PLAYLIST: Final = Path(str(files("aican_audio_source_playlist").joinpath("resources", "tin-can-agents.m3u")))


def _without_default(schema: JsonDict) -> None:
    _ = schema.pop("default", None)


class PlaylistSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "A playlist file, or a folder of them."},
    )

    path: Annotated[Path, AfterValidator(Path.expanduser)] = Field(
        default=DEFAULT_PLAYLIST,
        strict=False,
        json_schema_extra=_without_default,
        description=(
            "A playlist file, M3U, M3U8 or PLS, or a folder of them, each then named by its file, a leading `~` "
            "standing for the home directory. An entry is an audio file, whose path may start from the folder of its "
            "playlist, or an HTTP or HTTPS address. By default, the playlist shipped with this package, the 26 tracks "
            'of "Tin Can Agents" by Marc Gavanier, CC BY 4.0, played from the Internet Archive.'
        ),
    )
    timeout: Annotated[float, Field(gt=0.0)] = Field(
        default=10.0,
        strict=False,
        description="Seconds the opening of an HTTP entry, or any read from it, may take before it is given up.",
    )
