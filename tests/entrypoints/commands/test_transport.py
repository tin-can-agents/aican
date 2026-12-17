from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_kernel.events import Event
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice
from click.testing import CliRunner, Result

from aican.configuration.settings import LocalControlSettings
from aican.entrypoints.command_line import aican
from aican.entrypoints.control.orders import opened_local_control

pytestmark = pytest.mark.anyio

CHOOSABLE: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"
allowed = ["mumble", "loopback"]

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"

[transport.loopback]
"""


@dataclass(slots=True)
class Chooser:
    choice: TransportChoice
    asked: list[str] = field(default_factory=list[str])

    def cut(self) -> None: ...
    def notify(self, _sentence: str, _kind: str, /) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...

    async def choose_transport(self, name: str, /) -> TransportChoice:
        self.asked.append(name)
        return self.choice


async def unpublished(_event: Event, /) -> None: ...


@pytest.fixture
def session_bus(bus: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    return tmp_path


def invoked(home: Path, *arguments: str) -> Result:
    config = home / "config.toml"
    _ = config.write_text(CHOOSABLE, encoding="utf-8")
    return CliRunner().invoke(aican, ["--config", str(config), "transport", *arguments])


async def chosen_while_served(home: Path, name: str, choice: TransportChoice) -> tuple[Result, list[str]]:
    chooser = Chooser(choice=choice)
    async with opened_local_control(LocalControlSettings(), chooser, unpublished):
        result = await anyio.to_thread.run_sync(invoked, home, "use", name)
    return result, chooser.asked


async def test_a_transport_chosen_reaches_the_running_bridge(session_bus: Path) -> None:
    _, asked = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"))
    assert asked == ["loopback"]


async def test_a_transport_switched_to_is_said_to_last_until_the_session_ends(session_bus: Path) -> None:
    result, _ = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"))
    assert (result.exit_code, result.output) == (
        0,
        "the bridge now uses the transport loopback, until the session ends\n",
    )


async def test_a_transport_already_used_is_said_to_be_kept_until_the_session_ends(session_bus: Path) -> None:
    result, _ = await chosen_while_served(session_bus, "mumble", AlreadyOn(transport="mumble"))
    assert (result.exit_code, result.output) == (
        0,
        "the bridge already uses the transport mumble, and keeps it until the session ends\n",
    )


async def test_a_transport_that_cannot_open_fails_with_the_reason(session_bus: Path) -> None:
    kept = KeptOn(reason="the transport loopback could not open")
    result, _ = await chosen_while_served(session_bus, "loopback", kept)
    assert (result.exit_code, "the transport loopback could not open" in result.stderr) == (1, True)


async def test_a_transport_the_running_bridge_does_not_allow_fails_with_those_it_allows(session_bus: Path) -> None:
    refused = Disallowed(reason="the transport loopback is refused: the running bridge allows only mumble")
    result, _ = await chosen_while_served(session_bus, "loopback", refused)
    assert (result.exit_code, "the running bridge allows only mumble" in result.stderr) == (1, True)


async def test_a_transport_not_allowed_by_the_settings_is_a_wrong_usage(session_bus: Path) -> None:
    result, asked = await chosen_while_served(session_bus, "pipewire", SwitchedTo(transport="pipewire"))
    assert (result.exit_code, asked, "allowed are mumble, loopback" in result.stderr) == (2, [], True)


async def test_without_a_running_bridge_a_choice_fails_with_the_reason(session_bus: Path) -> None:
    result = await anyio.to_thread.run_sync(invoked, session_bus, "use", "loopback")
    assert (result.exit_code, "no bridge answers as io.github.tin_can_agents.Aican" in result.stderr) == (1, True)


def test_without_a_session_bus_a_choice_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={tmp_path / 'none'}")
    result = invoked(tmp_path, "use", "loopback")
    assert (result.exit_code, "the session bus cannot be reached" in result.stderr) == (1, True)


def test_the_transports_allowed_are_listed_with_the_default_marked(tmp_path: Path) -> None:
    result = invoked(tmp_path, "list")
    assert (result.exit_code, result.output) == (0, "mumble (default)\nloopback\n")
