from typing import Annotated, ClassVar, Final, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

APP_NAME: Final = "aican"
MOVED: Final = {
    "target": "tool_sound.pipewire.target moved to tool_sound.pipewire.targets.programs, an existing output per entry"
}

type EntryName = Literal["programs", "alarm", "notification"]


def _keys_of(data: object) -> set[str]:
    return {str(key) for key in cast("dict[object, object]", data)} if isinstance(data, dict) else set()


def _refused_if_moved(data: object) -> object:
    moved = sorted(MOVED.keys() & _keys_of(data))
    if moved:
        raise ValueError("; ".join(MOVED[key] for key in moved))
    return data


class PipeWireSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    program: str = Field(default="pw-record", description="The program run to capture the sound.")
    sink: Annotated[str, Field(min_length=1)] = Field(
        default=APP_NAME,
        description=(
            "The name the outputs the bridge creates start with, one per entry followed by its name, such as "
            "`aican.programs`, `aican.alarm` and `aican.notification`; a program is pointed at the one of its entry."
        ),
    )
    description: str = Field(
        default=APP_NAME, description="The name the desktop shows for those outputs, followed by the entry's name."
    )
    targets: dict[EntryName, str] = Field(
        default_factory=dict,
        description=(
            "Existing outputs, by their node names such as `alsa_output.…`, each taken for the entry it is given to "
            'instead of creating one, such as `{ programs = "alsa_output.usb" }`; `pactl list short sinks` lists '
            "them."
        ),
    )
    latency: str = Field(default="20ms", description="The latency the program asks of PipeWire.")

    @model_validator(mode="before")
    @classmethod
    def _a_moved_key_names_its_replacement(cls, data: object) -> object:
        return _refused_if_moved(data)
