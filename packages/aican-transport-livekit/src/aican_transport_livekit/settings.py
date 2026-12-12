from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar

from aican_transport.settings import DEFAULT_REFERENCE_DELAY, LISTENED, REFERENCE_DELAY
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

if TYPE_CHECKING:
    from collections.abc import Mapping


class LiveKitSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    url: Annotated[str, Field(pattern=r"^wss://[^/]+")] = Field(
        description="The LiveKit server's address, such as `wss://livekit.example.org`; never without TLS."
    )
    api_key: str = Field(
        min_length=1,
        description="The name of an API key pair of the LiveKit server made for the bridge alone, in its `keys`.",
    )
    api_secret: SecretStr = Field(
        min_length=32,
        description=(
            "The secret of that pair, with which the bridge makes its own short token for one room; best given by "
            "the variable `AICAN_TRANSPORT__LIVEKIT__API_SECRET`."
        ),
    )
    room: str = Field(default="aican", min_length=1, description="The room of the server the bridge calls from.")
    identity: str = Field(default="aican", min_length=1, description="The bridge's identity in the room.")
    queue_size_ms: int = Field(
        default=60,
        ge=20,
        multiple_of=10,
        description=(
            "Milliseconds of sound handed to LiveKit ahead of what it sends, a whole multiple of 10 from 20 on: "
            "more survives a longer pause of the bridge, less is sent sooner."
        ),
    )
    phones: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] | None = Field(
        default=None,
        description=(
            "The file where the bridge keeps the phones paired with it, which it alone writes. Unset, "
            "`~/.local/state/aican/livekit/phones.json`."
        ),
    )
    signing_key: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] | None = Field(
        default=None,
        description=(
            "The file of the key with which the bridge signs what it sends the phones, which it makes when there is "
            "none and which only its user may read. Unset, `~/.local/state/aican/livekit/bridge-key.pem`."
        ),
    )
    listened: frozenset[str] = Field(default=frozenset(), strict=False, description=LISTENED)
    reference_delay: float = Field(default=DEFAULT_REFERENCE_DELAY, ge=0, strict=False, description=REFERENCE_DELAY)


def phones_path(sections: Mapping[str, Mapping[str, object]]) -> Path | None:
    section = sections.get("transport")
    return LiveKitSettings.model_validate(dict(section)).phones if section else None
