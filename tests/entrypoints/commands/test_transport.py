import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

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


async def chosen_while_served(
    home: Path, name: str, choice: TransportChoice, *options: str
) -> tuple[Result, list[str]]:
    chooser = Chooser(choice=choice)
    async with opened_local_control(LocalControlSettings(), chooser, unpublished):
        result = await anyio.to_thread.run_sync(invoked, home, "use", name, *options)
    return result, chooser.asked


def adapter_in_file(home: Path) -> object:
    settings = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))
    return cast("dict[str, object]", settings["transport"])["adapter"]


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


async def test_a_transport_chosen_for_the_session_only_is_not_written(session_bus: Path) -> None:
    _ = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"))
    assert adapter_in_file(session_bus) == "mumble"


async def test_a_transport_chosen_permanently_reaches_the_running_bridge(session_bus: Path) -> None:
    _, asked = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"), "--permanent")
    assert asked == ["loopback"]


async def test_a_transport_switched_to_permanently_is_written_to_the_settings_file(session_bus: Path) -> None:
    _ = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"), "--permanent")
    assert adapter_in_file(session_bus) == "loopback"


async def test_a_transport_switched_to_permanently_is_said_to_be_kept_in_the_file(session_bus: Path) -> None:
    result, _ = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"), "--permanent")
    assert (result.exit_code, result.output) == (
        0,
        f"the bridge now uses the transport loopback, and {session_bus / 'config.toml'} names it from now on\n",
    )


async def test_a_transport_already_used_permanently_is_written_to_the_settings_file(session_bus: Path) -> None:
    _ = await chosen_while_served(session_bus, "loopback", AlreadyOn(transport="loopback"), "--permanent")
    assert adapter_in_file(session_bus) == "loopback"


async def test_a_transport_already_used_permanently_is_said_to_be_kept_in_the_file(session_bus: Path) -> None:
    result, _ = await chosen_while_served(session_bus, "loopback", AlreadyOn(transport="loopback"), "--permanent")
    assert (result.exit_code, result.output) == (
        0,
        f"the bridge already uses the transport loopback, and {session_bus / 'config.toml'} names it from now on\n",
    )


async def test_a_transport_that_cannot_open_is_not_written_permanently(session_bus: Path) -> None:
    kept = KeptOn(reason="the transport loopback could not open")
    _ = await chosen_while_served(session_bus, "loopback", kept, "--permanent")
    assert adapter_in_file(session_bus) == "mumble"


async def test_a_transport_the_running_bridge_refuses_is_not_written_permanently(session_bus: Path) -> None:
    refused = Disallowed(reason="the transport loopback is refused: the running bridge allows only mumble")
    _ = await chosen_while_served(session_bus, "loopback", refused, "--permanent")
    assert adapter_in_file(session_bus) == "mumble"


async def test_without_a_running_bridge_a_permanent_choice_is_written_to_the_settings_file(session_bus: Path) -> None:
    _ = await anyio.to_thread.run_sync(invoked, session_bus, "use", "loopback", "--permanent")
    assert adapter_in_file(session_bus) == "loopback"


async def test_without_a_running_bridge_a_permanent_choice_says_the_file_alone_names_it(session_bus: Path) -> None:
    result = await anyio.to_thread.run_sync(invoked, session_bus, "use", "loopback", "--permanent")
    alone = f"{session_bus / 'config.toml'} names the transport loopback from now on"
    assert (result.exit_code, result.output.startswith(alone)) == (0, True)


def test_without_a_session_bus_a_permanent_choice_is_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={tmp_path / 'none'}")
    _ = invoked(tmp_path, "use", "loopback", "--permanent")
    assert adapter_in_file(tmp_path) == "mumble"


async def test_a_permanent_choice_under_the_environment_variable_is_a_wrong_usage(
    session_bus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__ADAPTER", "mumble")
    result, asked = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"), "--permanent")
    assert (result.exit_code, asked, "AICAN_TRANSPORT__ADAPTER" in result.stderr) == (2, [], True)


async def test_a_permanent_choice_under_the_environment_variable_leaves_the_file(
    session_bus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__ADAPTER", "mumble")
    _ = await chosen_while_served(session_bus, "loopback", SwitchedTo(transport="loopback"), "--permanent")
    assert adapter_in_file(session_bus) == "mumble"


def unwritable(home: Path) -> Result:
    folder = home / "settings"
    folder.mkdir()
    config = folder / "config.toml"
    _ = config.write_text(CHOOSABLE, encoding="utf-8")
    folder.chmod(0o500)
    result = CliRunner().invoke(aican, ["--config", str(config), "transport", "use", "loopback", "--permanent"])
    folder.chmod(0o700)
    return result


async def test_a_settings_file_that_cannot_be_written_fails_with_the_reason(session_bus: Path) -> None:
    result = await anyio.to_thread.run_sync(unwritable, session_bus)
    assert (result.exit_code, "cannot be written, so it still names the transport it named" in result.stderr) == (
        1,
        True,
    )


async def test_a_transport_not_allowed_is_not_written_permanently(session_bus: Path) -> None:
    _ = await chosen_while_served(session_bus, "pipewire", SwitchedTo(transport="pipewire"), "--permanent")
    assert adapter_in_file(session_bus) == "mumble"
