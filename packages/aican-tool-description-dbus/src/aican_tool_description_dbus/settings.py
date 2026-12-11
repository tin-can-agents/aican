from typing import TYPE_CHECKING, Annotated, ClassVar, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PositiveFloat, PositiveInt, model_validator

from aican_tool_description_dbus.domain.application import Application

if TYPE_CHECKING:
    from collections.abc import Mapping

type BusName = Annotated[str, Field(pattern=r"^[A-Za-z_][\w-]*(\.[A-Za-z_][\w-]*)+$", max_length=255)]
type ObjectPath = Annotated[str, Field(pattern=r"^/([A-Za-z0-9_]+(/[A-Za-z0-9_]+)*)?$", max_length=255)]
type DescriptionLink = Annotated[str, Field(pattern=r"^(https://[^\s]+|/.+|~.*)$")]


def _a_desktop_file_id(desktop: str) -> str:
    if desktop.endswith(".desktop"):
        message = f"desktop names the entry without its suffix: {desktop.removesuffix('.desktop')!r}"
        raise ValueError(message)
    return desktop


type DesktopId = Annotated[
    str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$", max_length=255), AfterValidator(_a_desktop_file_id)
]


class DbusSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(
        default=5.0,
        description="Seconds the application on the bus has to describe itself, and a linked description to be read.",
    )
    largest: PositiveInt = Field(default=64, description="The most objects read from its tree.")


class DbusKeys(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    dbus: BusName | None = Field(
        default=None, description="The tool's well-known name on the session bus, such as `org.mpris.MediaPlayer2.vlc`."
    )
    dbus_path: ObjectPath | None = Field(
        default=None,
        description=(
            "The object the linked descriptions describe, such as `/org/mpris/MediaPlayer2`: a description file "
            "names its interfaces, not the path they live at. Required with `dbus_description`."
        ),
    )
    dbus_description: tuple[DescriptionLink, ...] = Field(
        default=(),
        description=(
            "D-Bus introspection files describing the application, https links or local paths; when given, the "
            "running application is never introspected, and a commit pinned in a link freezes it."
        ),
    )
    desktop: DesktopId | None = Field(
        default=None,
        description=(
            "The id of the application's desktop entry, such as `vlc`, without `.desktop`: its launch joins the "
            "command sheet."
        ),
    )
    launch: tuple[Annotated[str, Field(min_length=1)], ...] = Field(
        default=(),
        description=(
            'The program and arguments that launch the application, such as `["cvlc", "--control", "dbus"]`, '
            "instead of its desktop entry: run without a shell, followed by the paths or addresses given, and told "
            "the output of its channel in `PULSE_SINK`."
        ),
    )

    @model_validator(mode="after")
    def _a_description_describes_one_object_of_a_name(self) -> Self:
        if self.dbus_description and self.dbus is None:
            message = "a dbus_description is linked without a dbus name"
            raise ValueError(message)
        if self.dbus_description and self.dbus_path is None:
            message = "a dbus_description is linked without its dbus_path"
            raise ValueError(message)
        if self.dbus_path is not None and not self.dbus_description:
            message = "a dbus_path is given without a dbus_description"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_launch_launches_a_d_bus_application_one_way(self) -> Self:
        if self.desktop is not None and self.dbus is None:
            message = "a desktop entry is named without a dbus name"
            raise ValueError(message)
        if self.launch and self.dbus is None:
            message = "a launch command is declared without a dbus name"
            raise ValueError(message)
        if self.launch and self.desktop is not None:
            message = "a tool is launched either by its desktop entry or by its launch command, not both"
            raise ValueError(message)
        return self


def application_of(alias: str, declared: Mapping[str, object]) -> Application | None:
    keys = DbusKeys.model_validate({name: value for name, value in declared.items() if name in DbusKeys.model_fields})
    if keys.dbus is None:
        return None
    return Application(
        alias=alias,
        name=keys.dbus,
        path=keys.dbus_path,
        descriptions=keys.dbus_description,
        desktop=keys.desktop,
        launch=keys.launch,
    )
