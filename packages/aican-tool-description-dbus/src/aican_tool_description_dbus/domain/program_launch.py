from aican_tool_description.commands import NO_HINTS, Command

from aican_tool_description_dbus.domain.desktop_entry import TARGETS, targets_input


def program_launch_command(alias: str, argv: tuple[str, ...]) -> Command:
    return Command(
        name="launch",
        title=f"Launch {alias}",
        description=f"Starts {' '.join(argv)}, followed by the paths or addresses given.",
        parameters=targets_input(TARGETS["U"]),
        action={"kind": "program-launch", "argv": list(argv)},
        hints=NO_HINTS,
    )
