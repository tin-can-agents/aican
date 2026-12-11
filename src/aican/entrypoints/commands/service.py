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

from aican.configuration.sections import Refused, chosen_adapters, report
from aican.configuration.settings import read_config, unit_file
from aican.entrypoints.control.orders import resumed_bridge
from aican.entrypoints.control.tools import loaded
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


def _chosen(config: Path) -> frozenset[str]:
    adapters = chosen_adapters(read_config(config))
    if isinstance(adapters, Refused):
        message = f"the settings of {config} are refused, so nothing started:\n{report(adapters)}"
        raise click.ClickException(message)
    return adapters


def run_bridge(config: Path, environment: Environment, replace: Replace) -> Never:
    adapters = _chosen(config)
    launch = launched((_script(BRIDGE), "--config", str(config)), launches_of(adapters), environment)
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


@click.command(
    help=(
        "Bring the running bridge back after its agent has hung up, without leaving the call: the bridge launches a "
        "new agent and the conversation resumes. While an agent is on the line, a paused listening resumes. The bridge is reached "
        "through the local control of the settings, on the session bus."
    )
)
@click.pass_obj
def resume(invocation: Invocation) -> None:
    settings = loaded(invocation.config)
    try:
        resumed = anyio.run(resumed_bridge, settings.local_control)
    except OSError as error:
        message = f"the session bus cannot be reached: {error}"
        raise click.ClickException(message) from error
    if resumed is not None:
        message = f"the bridge cannot be asked to resume: {resumed.reason}"
        raise click.ClickException(message)
    said(["asked the bridge to resume the conversation, if its agent had hung up or its listening was paused"], console())
