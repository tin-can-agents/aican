from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Never, assert_never

import anyio
import click
from aican_kernel.commands import Command, Done, Failed, Kind, Parameter

from aican.configuration.sections import Refused, adapter_sections, report
from aican.configuration.settings import read_config
from aican.libraries.console.console import console, said

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from aican.libraries.console.invocation import Invocation


def _type(kind: Kind) -> click.ParamType[object, Never]:
    match kind:
        case Kind.TEXT:
            return click.STRING
        case Kind.INTEGER:
            return click.INT
        case Kind.NUMBER:
            return click.FLOAT
        case Kind.FLAG:
            return click.BOOL
        case Kind.PATH:
            return click.Path(path_type=Path)
        case _:
            assert_never(kind)


def spelled(identifier: str) -> str:
    return identifier.replace("_", "-")


def _parameter(declared: Parameter) -> click.Parameter:
    if declared.positional:
        return click.Argument(
            [declared.name], type=_type(declared.kind), nargs=-1 if declared.many else 1, required=declared.required
        )
    flag = f"--{spelled(declared.name)}"
    if declared.kind is Kind.FLAG:
        return click.Option([flag, declared.name], is_flag=True, type=_type(declared.kind), help=declared.help)
    return click.Option(
        [flag, declared.name],
        type=_type(declared.kind),
        multiple=declared.many,
        required=declared.required,
        help=declared.help,
    )


def _epilog(parameters: tuple[Parameter, ...]) -> str | None:
    described = [f"{each.name.upper()}: {each.help}" for each in parameters if each.positional]
    return "\n\n".join(described) or None


def _verb(port: str, adapter: str, command: Command) -> click.Command:
    @click.pass_obj
    def run(invocation: Invocation, **arguments: object) -> None:
        sections = adapter_sections(read_config(invocation.config), port, adapter)
        if isinstance(sections, Refused):
            message = f"the settings of {invocation.config} are refused:\n{report(sections)}"
            raise click.ClickException(message)
        outcome = anyio.run(command.run, sections, arguments)
        match outcome:
            case Done(lines=lines):
                said(lines, console())
            case Failed(message=message):
                raise click.ClickException(message)
            case _:
                assert_never(outcome)

    return click.Command(
        spelled(command.name),
        callback=run,
        params=[_parameter(each) for each in command.parameters],
        help=command.help,
        epilog=_epilog(command.parameters),
    )


def _named(name: str) -> tuple[str, str]:
    port, adapter, _ = name.split(".", maxsplit=2)
    return port, adapter


def adapter_groups(registered: Sequence[tuple[str, Command]]) -> list[click.Group]:
    verbs: defaultdict[str, defaultdict[str, list[click.Command]]] = defaultdict(lambda: defaultdict(list))
    for name, command in registered:
        port, adapter = _named(name)
        verbs[port][adapter].append(_verb(port, adapter, command))
    return [
        click.Group(
            spelled(port),
            commands=[
                click.Group(
                    spelled(adapter), commands=commands, help=f"The commands of the {spelled(adapter)} adapter."
                )
                for adapter, commands in sorted(adapters.items())
            ],
            help=f"The commands of the adapters of the {spelled(port)} port.",
        )
        for port, adapters in sorted(verbs.items())
    ]


def _joined(core: click.Command | None, adapters: click.Group) -> click.Group:
    match core:
        case click.Group(commands=verbs, help=described, callback=run):
            return click.Group(adapters.name, commands={**adapters.commands, **verbs}, help=described, callback=run)
        case _:
            return adapters


def merged(core: Mapping[str, click.Command], adapters: Sequence[click.Group]) -> dict[str, click.Command]:
    return {group.name or "": _joined(core.get(group.name or ""), group) for group in adapters}
