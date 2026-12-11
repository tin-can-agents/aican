from aican_tool_description.commands import NO_HINTS, Command
from aican_tool_description_dbus.domain.desktop_entry import URIS
from aican_tool_description_dbus.domain.program_launch import program_launch_command


def test_a_declared_launch_command_starts_its_program_with_any_number_of_addresses() -> None:
    assert program_launch_command("VLC", ("cvlc", "--control", "dbus")) == Command(
        name="launch",
        title="Launch VLC",
        description="Starts cvlc --control dbus, followed by the paths or addresses given.",
        action={"kind": "program-launch", "argv": ["cvlc", "--control", "dbus"]},
        parameters={
            "type": "object",
            "properties": {"targets": {"type": "array", "items": {"type": "string"}, "description": URIS}},
            "additionalProperties": False,
        },
        hints=NO_HINTS,
    )
