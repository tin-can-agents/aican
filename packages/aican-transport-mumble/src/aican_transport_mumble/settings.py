from pathlib import Path
from typing import ClassVar

from aican_transport.settings import DEFAULT_REFERENCE_DELAY, LISTENED, REFERENCE_DELAY
from pydantic import BaseModel, ConfigDict, Field, SecretStr


class MumbleSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    host: str = Field(description="The Mumble server's host name or address.")
    port: int = Field(default=64738, strict=False, description="The Mumble server's port.")
    password: SecretStr = Field(description="The server password.")
    username: str = Field(default="claude", description="The bridge's name on the server.")
    server_certificate: Path = Field(
        strict=False,
        description=(
            "The server certificate the bridge trusts, a PEM file: the bridge pins it rather than "
            "checking the server's name (ADR-003)."
        ),
    )
    listened: frozenset[str] = Field(default=frozenset(), strict=False, description=LISTENED)
    reference_delay: float = Field(default=DEFAULT_REFERENCE_DELAY, ge=0, strict=False, description=REFERENCE_DELAY)
