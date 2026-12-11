import os
import sysconfig
from dataclasses import dataclass
from functools import reduce
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never, Protocol

import click
from aican_kernel.discovery import registered_launches
from aican_kernel.launches import Launch

from aican.configuration.sections import Refused, chosen_adapters, report
from aican.configuration.settings import read_config

if TYPE_CHECKING:
    from collections.abc import Sequence
    from collections.abc import Set as AbstractSet

    from aican_kernel.launches import Environment

    from aican.libraries.console.invocation import Invocation

BRIDGE: Final = "aican-channel"


@dataclass(frozen=True, slots=True, kw_only=True)
class Launched:
    arguments: tuple[str, ...]
    environment: Environment


def _with_variables(environment: Environment, launch: Launch) -> Environment:
    return {**environment, **launch.variables(environment)}


def launched(command: tuple[str, ...], launches: Sequence[Launch], environment: Environment) -> Launched:
    prefixes = tuple(word for launch in launches for word in launch.prefix)
    return Launched(arguments=(*prefixes, *command), environment=reduce(_with_variables, launches, dict(environment)))


def launches_of(adapters: AbstractSet[str]) -> tuple[Launch, ...]:
    return tuple(launch for name, launch in registered_launches() if name in adapters and isinstance(launch, Launch))


class Replace(Protocol):
    def __call__(self, program: str, arguments: tuple[str, ...], environment: Environment, /) -> Never: ...


def run_bridge(config: Path, environment: Environment, replace: Replace) -> Never:
    adapters = chosen_adapters(read_config(config))
    if isinstance(adapters, Refused):
        message = f"the settings of {config} are refused, so nothing started:\n{report(adapters)}"
        raise click.ClickException(message)
    bridge = str(Path(sysconfig.get_path("scripts")) / BRIDGE)
    launch = launched((bridge, "--config", str(config)), launches_of(adapters), environment)
    program = launch.arguments[0]
    try:
        replace(program, launch.arguments, launch.environment)
    except OSError as error:
        message = f"{program}, which launches the bridge, cannot be run: {error.strerror}"
        raise click.ClickException(message) from error


@click.command(
    help=(
        "Run the bridge in this terminal until it is stopped, launched as the packages of the adapters chosen in "
        "the settings declare."
    )
)
@click.pass_obj
def run(invocation: Invocation) -> None:
    run_bridge(invocation.config, os.environ, os.execvpe)
