import io
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import click
from aican_kernel.adapter import Section
from aican_kernel.commands import Arguments, Command, Done, Failed, Kind, Parameter
from click.testing import CliRunner, Result

from aican.entrypoints.commands.adapter_commands import adapter_groups, merged
from aican.libraries.console.invocation import Invocation, Terminal

MUMBLE: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
ALL_ARGUMENTS: Final = (
    "{'depth': 2, 'dry_run': True, 'folders': (PosixPath('/srv/one'), PosixPath('/srv/two')), 'label': 'a', "
    "'ratio': 0.5, 'skipped': ('x', 'y')}"
)
CLIPS: Final = MUMBLE + '[clips.source]\nadapter = "folder"\n[clips.source.folder]\ndirectories = ["/srv/clips"]\n'


async def echoed(sections: Mapping[str, Section], arguments: Arguments, /) -> Done | Failed:
    return Done(lines=(f"{dict(sections)}", f"{dict(sorted(arguments.items()))}"))


async def failing(_sections: Mapping[str, Section], _arguments: Arguments, /) -> Done | Failed:
    return Failed(message="the folder cannot be read")


def parameter(name: str, kind: Kind, *, positional: bool, many: bool, required: bool) -> Parameter:
    return Parameter(name=name, help=f"The {name}.", kind=kind, positional=positional, many=many, required=required)


SCAN: Final = Command(
    name="scan_all",
    help="Scan the folders.",
    parameters=(
        parameter("label", Kind.TEXT, positional=False, many=False, required=False),
        parameter("depth", Kind.INTEGER, positional=False, many=False, required=False),
        parameter("ratio", Kind.NUMBER, positional=False, many=False, required=False),
        parameter("dry_run", Kind.FLAG, positional=False, many=False, required=False),
        parameter("skipped", Kind.TEXT, positional=False, many=True, required=False),
        parameter("folders", Kind.PATH, positional=True, many=True, required=False),
    ),
    run=echoed,
)
BROKEN: Final = Command(name="check", help="Check the folders.", parameters=(), run=failing)
FIRST: Final = Command(
    name="first",
    help="Take one folder.",
    parameters=(parameter("folder", Kind.PATH, positional=True, many=False, required=True),),
    run=echoed,
)


def ports() -> click.Group:
    registered = [
        ("audio_source.folder.scan_all", SCAN),
        ("audio_source.folder.check", BROKEN),
        ("audio_source.folder.first", FIRST),
    ]
    return click.Group("aican", commands=adapter_groups(registered))


def invoked(home: Path, settings: str, arguments: list[str]) -> Result:
    config = home / "config.toml"
    _ = config.write_text(settings, encoding="utf-8")
    invocation = Invocation(config=config, terminal=Terminal(incoming=io.StringIO(), outgoing=io.StringIO()))
    return CliRunner().invoke(ports(), arguments, obj=invocation)


def test_a_command_of_an_adapter_is_written_port_adapter_verb_with_dashes(tmp_path: Path) -> None:
    assert invoked(tmp_path, CLIPS, ["audio-source", "folder", "scan-all"]).exit_code == 0


def test_a_command_is_handed_its_sections_and_its_arguments(tmp_path: Path) -> None:
    result = invoked(
        tmp_path,
        CLIPS,
        [
            "audio-source",
            "folder",
            "scan-all",
            "--label",
            "a",
            "--depth",
            "2",
            "--ratio",
            "0.5",
            "--dry-run",
            "--skipped",
            "x",
            "--skipped",
            "y",
            "/srv/one",
            "/srv/two",
        ],
    )
    assert result.output.splitlines() == [
        "{'clips.source': {'directories': ['/srv/clips']}}",
        ALL_ARGUMENTS,
    ]


def test_a_single_argument_is_handed_alone(tmp_path: Path) -> None:
    result = invoked(tmp_path, CLIPS, ["audio-source", "folder", "first", "/srv/one"])
    assert result.output.splitlines()[1] == "{'folder': PosixPath('/srv/one')}"


def test_a_failed_command_exits_with_one_and_its_message_on_the_error_output(tmp_path: Path) -> None:
    result = invoked(tmp_path, CLIPS, ["audio-source", "folder", "check"])
    assert (result.exit_code, "the folder cannot be read" in result.stderr) == (1, True)


def test_a_command_is_refused_wrong_settings(tmp_path: Path) -> None:
    result = invoked(tmp_path, "[voice_activity]\nbarge_in = 'soon'\n", ["audio-source", "folder", "check"])
    assert (result.exit_code, "are refused" in result.stderr) == (1, True)


def test_the_help_of_a_command_describes_its_options_and_its_arguments(tmp_path: Path) -> None:
    helped = invoked(tmp_path, CLIPS, ["audio-source", "folder", "scan-all", "--help"]).output
    assert ("--dry-run" in helped, "The ratio." in helped, "FOLDERS: The folders." in helped) == (True, True, True)


def test_a_command_without_arguments_has_no_epilog(tmp_path: Path) -> None:
    helped = invoked(tmp_path, CLIPS, ["audio-source", "folder", "check", "--help"]).output
    assert helped.rstrip().endswith("Show this message and exit.")


def core() -> dict[str, click.Command]:
    return {"audio-source": click.Group("audio-source", commands=[click.Command("use")], help="Choose a source.")}


def merged_ports() -> dict[str, click.Command]:
    return merged(core(), adapter_groups([("audio_source.folder.check", BROKEN), ("clips.folder.first", FIRST)]))


def verbs_of(command: click.Command) -> list[str]:
    return sorted(command.commands) if isinstance(command, click.Group) else []


def test_a_group_of_the_core_keeps_its_verbs_beside_the_adapters_of_its_port() -> None:
    assert verbs_of(merged_ports()["audio-source"]) == ["folder", "use"]


def test_a_group_of_the_core_keeps_what_it_runs_when_its_port_has_adapters() -> None:
    assert (
        merged({"clips": click.Group("clips", callback=print)}, adapter_groups([("clips.folder.first", FIRST)]))[
            "clips"
        ].callback
        is print
    )


def test_a_group_of_the_core_keeps_its_help_when_its_port_has_adapters() -> None:
    assert merged_ports()["audio-source"].help == "Choose a source."


def test_a_port_without_a_group_of_the_core_keeps_the_group_of_its_adapters() -> None:
    assert merged_ports()["clips"].help == "The commands of the adapters of the clips port."
