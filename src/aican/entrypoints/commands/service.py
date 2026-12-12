import os
import sysconfig
from dataclasses import dataclass
from functools import partial, reduce
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING, Final, Never, Protocol

import anyio
import click
from aican_kernel.discovery import registered_launches
from aican_kernel.launches import Launch
from pydantic import TypeAdapter, ValidationError

from aican.configuration.sections import Refused, chosen_adapters, report
from aican.configuration.settings import read_config, unit_file
from aican.libraries.console.console import console, said
from aican.libraries.user_unit.user_unit import installed, literal, quoted, stopped, uninstalled

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence
    from collections.abc import Set as AbstractSet

    from aican_kernel.launches import Environment

    from aican.libraries.console.invocation import Invocation
    from aican.libraries.user_unit.user_unit import CommandFailed

BRIDGE: Final = "aican-bridge"
COMMAND: Final = "aican"
UNIT: Final = "aican.service"
LAUNCHED_FROM: Final = "AICAN_LAUNCHED_FROM"
VARIABLES: Final = TypeAdapter[dict[str, str]](dict[str, str])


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


def _script(name: str) -> str:
    return str(Path(sysconfig.get_path("scripts")) / name)


def _refusal(config: Path, refused: Refused) -> str:
    return f"the settings of {config} are refused, so nothing started:\n{report(refused)}"


def _chosen(config: Path) -> frozenset[str]:
    adapters = chosen_adapters(read_config(config))
    if isinstance(adapters, Refused):
        raise click.ClickException(_refusal(config, adapters))
    return adapters


def launched_from(environment: Environment) -> dict[str, str]:
    current = {name: value for name, value in environment.items() if name != LAUNCHED_FROM}
    try:
        return VARIABLES.validate_json(environment.get(LAUNCHED_FROM, ""))
    except ValidationError:
        return current


def launch_failure(config: Path, environment: Environment, replace: Replace) -> str:
    adapters = chosen_adapters(read_config(config))
    if isinstance(adapters, Refused):
        return _refusal(config, adapters)
    origin = launched_from(environment)
    launch = launched((_script(BRIDGE), "--config", str(config)), launches_of(adapters), origin)
    program = launch.arguments[0]
    try:
        replace(program, launch.arguments, {**launch.environment, LAUNCHED_FROM: VARIABLES.dump_json(origin).decode()})
    except OSError as error:
        return f"{program}, which launches the bridge, cannot be run: {error.strerror}"


def run_bridge(config: Path, environment: Environment, replace: Replace) -> Never:
    raise click.ClickException(launch_failure(config, environment, replace))


@click.command(
    help=(
        "Run the bridge in this terminal until it is stopped, launched as the packages of the adapters chosen in "
        "the settings declare."
    )
)
@click.pass_obj
def run(invocation: Invocation) -> None:
    run_bridge(invocation.config, os.environ, os.execvpe)


def unit(config: Path, directory: Path, search: str) -> str:
    template = files("aican").joinpath("resources", UNIT).read_text(encoding="utf-8")
    return Template(template).substitute(
        program=quoted(_script(COMMAND)),
        config=quoted(str(config.absolute())),
        directory=literal(str(directory)),
        path=quoted(f"PATH={search}"),
    )


def _done(action: Callable[[], Awaitable[CommandFailed | None]]) -> None:
    failed = anyio.run(action)
    if failed is not None:
        message = f"{' '.join(failed.command)} failed: {failed.reason}"
        raise click.ClickException(message)


@click.command(
    help=(
        "Install the bridge as a service that starts with the machine, without waiting for a login: its systemd user "
        "unit is written and enabled, and your services are kept running when you are logged out. Run it from the "
        "folder the agent works in; run it again after moving Aican, that folder or the settings file."
    )
)
@click.pass_obj
def install(invocation: Invocation) -> None:
    _ = _chosen(invocation.config)
    directory = Path.cwd()
    _done(partial(installed, unit_file(UNIT), unit(invocation.config, directory, os.environ["PATH"])))
    said(
        [
            f"installed {unit_file(UNIT)}: the bridge starts with the machine, and its agent works in {directory}",
            f"to start it now: systemctl --user start {UNIT}",
        ],
        console(),
    )


@click.command(help="Stop the service and remove its systemd user unit. Your other services are left alone.")
def uninstall() -> None:
    _done(partial(uninstalled, unit_file(UNIT)))
    said([f"removed {unit_file(UNIT)}"], console())


@click.command(help="Stop the service until the machine starts again.")
def stop() -> None:
    _done(partial(stopped, unit_file(UNIT)))
    said(["stopped: the bridge starts again with the machine"], console())
