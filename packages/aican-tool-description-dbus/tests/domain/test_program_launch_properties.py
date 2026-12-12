from aican_tool_description_dbus.domain.program_launch import program_launch_command
from hypothesis import given
from hypothesis import strategies as st

ALIASES = st.text(min_size=1)
ARGVS = st.lists(st.text(min_size=1), min_size=1, max_size=5).map(tuple[str, ...])


@given(ALIASES, ARGVS)
def test_a_launch_starts_exactly_the_program_it_declares(alias: str, argv: tuple[str, ...]) -> None:
    assert program_launch_command(alias, argv).action == {"kind": "program-launch", "argv": list(argv)}


@given(ALIASES, ARGVS)
def test_a_launch_is_titled_after_its_application(alias: str, argv: tuple[str, ...]) -> None:
    assert program_launch_command(alias, argv).title == f"Launch {alias}"


@given(ALIASES, ARGVS)
def test_a_launch_describes_the_command_line_it_starts(alias: str, argv: tuple[str, ...]) -> None:
    assert " ".join(argv) in program_launch_command(alias, argv).description


@given(ALIASES, ARGVS, ARGVS)
def test_every_launch_takes_the_same_input_whatever_it_starts(
    alias: str, argv: tuple[str, ...], other: tuple[str, ...]
) -> None:
    assert program_launch_command(alias, argv).parameters == program_launch_command(alias, other).parameters
