from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Self
from urllib.parse import urlsplit

from aican_speech.settings import HANDED
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl, PositiveFloat, TypeAdapter, model_validator

from aican_speech_openai.domain.address import PORT, launches, served_here

if TYPE_CHECKING:
    from collections.abc import Mapping


def _http_url(value: str) -> str:
    return str(TypeAdapter(HttpUrl).validate_python(value))


def own(section: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in section.items() if key not in HANDED}


def handed(section: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in section.items() if key in HANDED}


class OpenAISettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    url: Annotated[str, AfterValidator(_http_url)] = Field(
        default="http://127.0.0.1:8123",
        description=(
            "The speech server: Voxtral by default, or any server with the OpenAI speech API (`POST "
            "/v1/audio/speech`) that streams raw PCM for the replies, with vLLM-Omni's `stream` field, "
            "and returns WAV for the acknowledgements and announcements."
        ),
    )
    model: str = Field(default="mistralai/Voxtral-4B-TTS-2603", description="The model the speech server is asked for.")
    voice: str | None = Field(
        default=None,
        description=(
            "A voice of the speech server, such as Voxtral's `neutral_female` or `fr_female`; unset, the language's."
        ),
    )
    timeout: PositiveFloat = Field(
        default=120.0,
        description=(
            "Seconds the bridge waits on the speech server for any step of a request, reading a whole "
            "acknowledgement or announcement among them, before giving up on it; never below "
            "`connect_timeout` and `first_audio_timeout`."
        ),
    )
    connect_timeout: PositiveFloat = Field(
        default=5.0,
        description=(
            "Seconds the bridge waits for the speech server to accept the connection before giving up on "
            "the sentence and going on to the next. A cautious value rather than a measured one: it "
            "leaves room for the two retries of a lost connection request that Linux sends after one and "
            "three seconds."
        ),
    )
    first_audio_timeout: PositiveFloat = Field(
        default=10.0,
        description=(
            "Seconds the bridge waits from the request, connection included, to the first audio of a "
            "reply's sentence before giving up on it and going on to the next; once the audio flows, only"
            " `timeout` applies. Over 3,120 sentences the first audio came in 0.22 s at the 99th "
            "percentile and 0.43 s at most (ADR-027)."
        ),
    )
    health: str = Field(
        default="/health",
        description=(
            "The route the bridge polls at start until the speech server answers; empty for a server "
            "without one, which is then taken as ready."
        ),
    )

    launch: bool | None = Field(
        default=None,
        strict=False,
        description=(
            "Whether the bridge starts Voxtral on this machine with the speech synthesis and stops it with it, "
            f"only for a `url` on this machine at port {PORT}; `false` for a server run apart, which the bridge "
            "neither starts nor stops; unset, true for such a `url` and false for any other. A server that "
            "already runs is used as it is and never stopped."
        ),
    )

    @property
    def here(self) -> bool:
        address = urlsplit(self.url)
        return served_here(address.hostname, address.port)

    @property
    def launches(self) -> bool:
        return launches(asked=self.launch, here=self.here)

    @model_validator(mode="after")
    def _only_a_server_here_is_launched(self) -> Self:
        if self.launch and not self.here:
            message = f"launch needs a url on this machine at port {PORT}"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _the_connection_is_bounded_by_the_timeout(self) -> Self:
        if self.connect_timeout > self.timeout:
            message = "connect_timeout must not exceed timeout"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _the_first_audio_is_bounded_by_the_timeout(self) -> Self:
        if self.first_audio_timeout > self.timeout:
            message = "first_audio_timeout must not exceed timeout"
            raise ValueError(message)
        return self


class Compressor(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="ignore")

    enabled: bool
    threshold: float
    ratio: float
    attack: float
    release: float
    makeup: float


class PostProcessing(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="ignore")

    speed: float
    compressor: Compressor


class Handed(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    gain: float
    cache_directory: Path = Field(strict=False)
    language_voice: str
    probe_sentence: str
    post_processing: PostProcessing
