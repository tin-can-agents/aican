from typing import Annotated, ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field

APP_NAME: Final = "aican"


class PipeWireSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    program: str = Field(default="pw-record", description="The program run to capture the sound.")
    sink: Annotated[str, Field(min_length=1)] = Field(
        default=APP_NAME, description="The name of the output the bridge creates, which a program is pointed at."
    )
    description: str = Field(default=APP_NAME, description="The name the desktop shows for that output.")
    target: str | None = Field(
        default=None,
        description=(
            "An existing output, by its node name such as `alsa_output.usb-…`, whose sound is taken "
            "instead of creating one; `pactl list short sinks` lists them."
        ),
    )
    latency: str = Field(default="20ms", description="The latency the program asks of PipeWire.")
