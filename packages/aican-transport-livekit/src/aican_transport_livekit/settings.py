from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field, SecretStr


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
