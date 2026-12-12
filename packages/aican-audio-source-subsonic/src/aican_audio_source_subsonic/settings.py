from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, PositiveFloat, PositiveInt, SecretStr


class SubsonicSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": (
                "A playlist, or songs drawn at random, from a server of the Subsonic API, such as Navidrome."
            )
        },
    )

    url: HttpUrl = Field(
        strict=False,
        description="The address of a server of the Subsonic API, such as Navidrome, without its `/rest` path.",
    )
    user: str = Field(description="The user whose library the songs come from.")
    password: SecretStr = Field(
        description=(
            "That user's password, best given in an environment variable such as "
            "`AICAN_HOLD_MUSIC__SUBSONIC__PASSWORD` rather than in the file; only a token salted afresh for "
            "each request is sent, never the password."
        )
    )
    batch: Annotated[int, Field(ge=1, le=500)] = Field(
        default=50,
        strict=False,
        description="How many random songs are asked at once, at most the 500 Subsonic allows.",
    )
    playlist: str | None = Field(
        default=None,
        description=(
            "The playlist of the server to play, by its plain name; unset, songs of the whole library, drawn at "
            "random by the server among those the filters below keep."
        ),
    )
    genre: str | None = Field(default=None, description="Only songs of this genre; unset, any genre.")
    from_year: int | None = Field(
        default=None, strict=False, description="Only songs from this year on; unset, any year."
    )
    to_year: int | None = Field(default=None, strict=False, description="Only songs up to this year; unset, any year.")
    music_folder_id: str | None = Field(
        default=None, description="Only songs of the library's folder with this id; unset, every folder."
    )
    stream_format: str | None = Field(
        default=None,
        description="The format the server transcodes the songs to, such as `opus` or `mp3`; unset, its own choice.",
    )
    max_bit_rate: PositiveInt | None = Field(
        default=None,
        strict=False,
        description="The highest bit rate, in kbit/s, the server streams at; unset, its own choice.",
    )
    timeout: PositiveFloat = Field(
        default=10.0,
        strict=False,
        description=(
            "Seconds a request to the server, the opening of a song or any read from it may take before the "
            "rest of the hold falls silent."
        ),
    )
