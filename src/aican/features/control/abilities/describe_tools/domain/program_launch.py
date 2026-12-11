from aican.features.control.abilities.describe_tools.domain.desktop_entry import TARGETS, targets_input
from aican.features.control.domain.action import ProgramLaunch, document_of
from aican.features.control.domain.sheet import NO_HINTS, Command


def program_launch_command(alias: str, argv: tuple[str, ...]) -> Command:
    return Command(
        name="launch",
        title=f"Launch {alias}",
        description=f"Starts {' '.join(argv)}, followed by the paths or addresses given.",
        input_schema=targets_input(TARGETS["U"]),
        action=document_of(ProgramLaunch(argv=argv)),
        hints=NO_HINTS,
    )
