from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_kernel.events import Event
from aican_local_control.choices import KeptOn, TransportChoice
from click.testing import CliRunner, Result

from aican.configuration.settings import LocalControlSettings
from aican.entrypoints.command_line import aican
from aican.entrypoints.control.orders import opened_local_control

pytestmark = pytest.mark.anyio

VALID: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""


@dataclass(slots=True)
class Switches:
    asked: list[str] = field(default_factory=list[str])

    def cut(self) -> None: ...
    def notify(self, _sentence: str, _kind: str, /) -> None: ...

    def pause(self) -> None:
        self.asked.append("pause")

    def resume(self) -> None:
        self.asked.append("resume")

    async def choose_transport(self, name: str, /) -> TransportChoice:
        self.asked.append(f"transport {name}")
        return KeptOn(transport=name, reason="this fake switches only the listening")


async def unpublished(_event: Event, /) -> None: ...


@pytest.fixture
def session_bus(bus: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    return tmp_path


def switched(home: Path, verb: str) -> Result:
    config = home / "config.toml"
    _ = config.write_text(VALID, encoding="utf-8")
    return CliRunner().invoke(aican, ["--config", str(config), "listening", verb])


async def switched_while_served(home: Path, verb: str) -> tuple[Result, list[str]]:
    orders = Switches()
    async with opened_local_control(LocalControlSettings(), orders, unpublished):
        result = await anyio.to_thread.run_sync(switched, home, verb)
    return result, orders.asked


@pytest.mark.parametrize("verb", ["pause", "resume"])
async def test_a_switch_of_the_listening_reaches_the_running_bridge(session_bus: Path, verb: str) -> None:
    _, asked = await switched_while_served(session_bus, verb)
    assert asked == [verb]


@pytest.mark.parametrize("verb", ["pause", "resume"])
async def test_a_switch_of_the_listening_says_what_was_asked(session_bus: Path, verb: str) -> None:
    result, _ = await switched_while_served(session_bus, verb)
    assert f"asked the bridge to {verb} the listening" in result.output


@pytest.mark.parametrize("verb", ["pause", "resume"])
async def test_without_a_running_bridge_a_switch_fails_with_the_reason(session_bus: Path, verb: str) -> None:
    result = await anyio.to_thread.run_sync(switched, session_bus, verb)
    assert (result.exit_code, "no bridge answers as io.github.tin_can_agents.Aican" in result.stderr) == (1, True)


def test_without_a_session_bus_a_switch_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={tmp_path / 'none'}")
    result = switched(tmp_path, "pause")
    assert (result.exit_code, "the session bus cannot be reached" in result.stderr) == (1, True)
