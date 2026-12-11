import io
import json
import os
import sys
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final, cast

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_tool_server.ports import Catalogue
from dbus_fast.aio import MessageBus

from aican.entrypoints.command_line import aican
from aican.entrypoints.control.relay import Relay, relaying
from aican.entrypoints.serve_tool import main
from aican.libraries.console.invocation import Terminal

TRANSPORT: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
PLAYER: Final = """<node name="/Player_Interface">
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="PlayPause"/>
    <property name="Volume" type="d" access="readwrite"/>
  </interface>
</node>
"""
ENTRY: Final = "[Desktop Entry]\nType=Application\nName=VLC media player\nExec=vlc %U\n"
HANDSHAKE: Final = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "claude", "version": "0"}},
}
SERVE_TOOL: Final = Path(sys.executable).with_name("aican-serve-tool")
QUIET: Final = Terminal(incoming=io.StringIO(), outgoing=io.StringIO())


def configured(home: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    spec = home / "org.mpris.MediaPlayer2.Player.xml"
    _ = spec.write_text(PLAYER, encoding="utf-8")
    applications = home / "data" / "applications"
    applications.mkdir(parents=True)
    _ = (applications / "vlc.desktop").write_text(ENTRY, encoding="utf-8")
    monkeypatch.setenv("XDG_DATA_HOME", str(home / "data"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(home / "none"))
    tool = (
        '[[tools]]\nalias = "VLC"\ndbus = "org.mpris.MediaPlayer2.vlc"\ndbus_path = "/org/mpris/MediaPlayer2"\n'
        f'dbus_description = ["{spec}"]\ndesktop = "vlc"\n'
    )
    config = home / "config.toml"
    _ = config.write_text(f'{TRANSPORT}\n{tool}\n[command_sheets]\ndirectory = "{home / "sheets"}"\n', encoding="utf-8")
    return ["--config", str(config)]


def chosen(arguments: list[str], answer: str) -> list[str]:
    verb = "allow" if answer == "y\n" else "deny"
    aican.main([*arguments, "tools", verb, "VLC"], obj=QUIET, standalone_mode=False)
    return [*arguments, "--alias", "VLC"]


type Ask[T] = Callable[[Catalogue], Awaitable[T]]


@dataclass(frozen=True, slots=True)
class Asking[T]:
    ask: Ask[T]
    heard: list[T]

    async def serve(self, catalogue: Catalogue, /) -> None:
        self.heard.append(await self.ask(catalogue))


@dataclass(frozen=True, slots=True)
class AskingAdapter[T]:
    server: Asking[T]

    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Asking[T]]:
        yield self.server


def asked[T](arguments: list[str], ask: Ask[T]) -> T:
    heard: list[T] = []
    main(arguments, find=lambda _name: AskingAdapter(Asking(ask, heard)))
    return heard[0]


async def _names(catalogue: Catalogue) -> list[str]:
    return [command.name for command in catalogue.commands()]


def served(arguments: list[str]) -> list[str]:
    return asked(arguments, _names)


async def _introduced(catalogue: Catalogue) -> tuple[str, str, bool]:
    return catalogue.alias, catalogue.instructions, bool(catalogue.version)


def test_an_accepted_tool_serves_its_sheet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served(chosen(configured(tmp_path, monkeypatch), "y\n")) == [
        "org.mpris.MediaPlayer2.Player.PlayPause",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "org.mpris.MediaPlayer2.Player.Volume.Set",
        "launch",
    ]


def test_a_refused_tool_serves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served(chosen(configured(tmp_path, monkeypatch), "n\n")) == []


def test_a_tool_never_chosen_serves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served([*configured(tmp_path, monkeypatch), "--alias", "VLC"]) == []


def without_sheet(arguments: list[str], home: Path) -> list[str]:
    (home / "sheets" / "VLC.json").unlink()
    return arguments


def test_an_accepted_tool_whose_sheet_is_gone_serves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served(without_sheet(chosen(configured(tmp_path, monkeypatch), "y\n"), tmp_path)) == []


def test_a_tool_that_is_not_declared_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit, match=r"not declared in \[\[tools\]\]: ghost"):
        main([*configured(tmp_path, monkeypatch), "--alias", "ghost"])


def test_a_tool_the_bridge_does_not_serve_is_refused(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    _ = config.write_text(f'{TRANSPORT}\n[[tools]]\nalias = "grep"\ncommand = "grep"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="grep is not served by the bridge"):
        main(["--config", str(config), "--alias", "grep"])


def test_the_service_introduces_the_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert asked(chosen(configured(tmp_path, monkeypatch), "y\n"), _introduced) == (
        "VLC",
        (
            "The commands of VLC the user accepted in the terminal before this session, drawn up from the "
            "machine-readable descriptions the application publishes; nothing else of the machine is reachable here."
        ),
        True,
    )


async def _answered(arguments: list[str]) -> str:
    service = await anyio.run_process([str(SERVE_TOOL), *arguments], input=f"{json.dumps(HANDSHAKE)}\n".encode())
    answer = cast("dict[str, dict[str, dict[str, str]]]", json.loads(service.stdout.splitlines()[0]))
    return answer["result"]["serverInfo"]["name"]


def test_the_service_answers_on_stdio_named_after_the_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert anyio.run(_answered, chosen(configured(tmp_path, monkeypatch), "y\n")) == "VLC"


@pytest.mark.anyio
async def test_a_tool_that_needs_a_secret_is_served_through_the_running_bridge(
    capsys: pytest.CaptureFixture[str],
) -> None:
    incoming, outgoing = os.pipe()
    os.close(outgoing)
    launch = (sys.executable, ("-c", "print('served by the bridge')"))
    with TemporaryDirectory(prefix="aican-") as folder:
        socket = Path(folder) / "0.sock"
        async with relaying((Relay(socket=socket, launch=launch),)):
            await anyio.to_thread.run_sync(partial(main, ["--through", str(socket)], incoming=incoming))
    os.close(incoming)
    assert capsys.readouterr().out == "served by the bridge\n"


def launched(home: Path, monkeypatch: pytest.MonkeyPatch, declared: str) -> list[str]:
    spec = home / "org.mpris.MediaPlayer2.Player.xml"
    _ = spec.write_text(PLAYER, encoding="utf-8")
    programs = home / "bin"
    programs.mkdir()
    player = programs / "fake-player"
    record = home / "record"
    os.mkfifo(record)
    written = f"pathlib.Path({str(record)!r}).write_text(repr([sys.argv[1:], os.environ.get('PULSE_SINK')]))"
    _ = player.write_text(f"#!{sys.executable}\nimport os, sys, pathlib\n{written}\n", encoding="utf-8")
    player.chmod(0o755)
    monkeypatch.setenv("PATH", f"{programs}:{os.environ['PATH']}")
    tool = (
        '[[tools]]\nalias = "VLC"\ndbus = "org.mpris.MediaPlayer2.vlc"\ndbus_path = "/org/mpris/MediaPlayer2"\n'
        f'dbus_description = ["{spec}"]\nlaunch = ["fake-player", "--control", "dbus"]\n{declared}'
    )
    config = home / "config.toml"
    sheets = f'[command_sheets]\ndirectory = "{home / "sheets"}"\n[tool_calls.dbus]\ntimeout = 0.5\n'
    _ = config.write_text(f'{TRANSPORT}\n{tool}\n[tool_sound.pipewire]\nsink = "call"\n{sheets}', encoding="utf-8")
    return ["--config", str(config)]


async def _launched(catalogue: Catalogue) -> str:
    return (await catalogue.call("launch", {"targets": ["https://example.org/radio.ogg"]})).text


async def _launch(arguments: list[str]) -> str:
    return await anyio.to_thread.run_sync(asked, arguments, _launched)


async def chosen_launch(home: Path, monkeypatch: pytest.MonkeyPatch, bus: str, declared: str = "") -> list[str]:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    return await anyio.to_thread.run_sync(chosen, launched(home, monkeypatch, declared), "y\n")


async def told(home: Path, bus: str, arguments: list[str]) -> str:
    heard: list[str] = []
    player = await MessageBus(bus_address=bus).connect()
    try:
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(_launch, arguments)
            heard.append(await anyio.Path(home / "record").read_text(encoding="utf-8"))
            _ = await player.request_name("org.mpris.MediaPlayer2.vlc")
    finally:
        player.disconnect()
    return heard[0]


@pytest.mark.anyio
async def test_a_declared_launch_runs_its_program_toward_the_output_of_the_programs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bus: str
) -> None:
    arguments = await chosen_launch(tmp_path, monkeypatch, bus)
    assert await told(tmp_path, bus, arguments) == repr(
        [["--control", "dbus", "https://example.org/radio.ogg"], "call.programs"]
    )


@pytest.mark.anyio
async def test_a_tool_declared_on_the_alarm_channel_is_launched_toward_the_output_of_the_alarm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bus: str
) -> None:
    arguments = await chosen_launch(tmp_path, monkeypatch, bus, 'channel = "alarm"\n')
    assert await told(tmp_path, bus, arguments) == repr(
        [["--control", "dbus", "https://example.org/radio.ogg"], "call.alarm"]
    )


@pytest.mark.anyio
async def test_a_declared_launch_of_a_running_tool_starts_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bus: str
) -> None:
    arguments = await chosen_launch(tmp_path, monkeypatch, bus)
    player = await MessageBus(bus_address=bus).connect()
    _ = await player.request_name("org.mpris.MediaPlayer2.vlc")
    try:
        said = await _launch(arguments)
    finally:
        player.disconnect()
    assert said == (
        "VLC already runs under org.mpris.MediaPlayer2.vlc and none of its accepted commands opens "
        "https://example.org/radio.ogg: nothing started"
    )
