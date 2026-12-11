from typing import TYPE_CHECKING

from aican_testing.conformance import nothing_wrong

if TYPE_CHECKING:
    from aican_kernel.launches import Environment, Launch


def _not_programs(prefix: tuple[str, ...]) -> list[str]:
    return [f"the prefix holds {word!r}, which is not a word of a command" for word in prefix if not word.strip()]


def _not_variables(variables: Environment) -> list[str]:
    return [f"{name!r} is not the name of a variable" for name in variables if not name or "=" in name]


class LaunchConformance:
    def test_the_prefix_is_the_words_of_a_command(self, launch: Launch) -> None:
        nothing_wrong(_not_programs(launch.prefix))

    def test_the_variables_are_named_as_variables(self, launch: Launch) -> None:
        nothing_wrong(_not_variables(launch.variables({})))
