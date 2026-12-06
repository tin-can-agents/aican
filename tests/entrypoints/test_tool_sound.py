import logging
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from typing import TYPE_CHECKING

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.discovery import Unfit, Unknown
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_tool_sound.ports import ToolSound, ToolSoundAdapter

from aican.configuration.settings import ToolSoundSettings
from aican.entrypoints import tool_sound
from aican.entrypoints.tool_sound import adapter_of, entered, section_of, sound_output

if TYPE_CHECKING:
    from aican_kernel.problems import Problem

pytestmark = pytest.mark.anyio


class Published(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


class Heard:
    async def heard(self) -> AsyncGenerator[bytes]:
        yield b"\x01\x00"


class Unopenable:
    async def __aenter__(self) -> ToolSound:
        message = "no device"
        raise OSError(message)

    async def __aexit__(self, *_exception: object) -> None:
        return None


class Refusing:
    @property
    def schema(self) -> Schema:
        return {}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    def output(self, _section: Section, /) -> str | None:
        return "refusing"

    def opened(self, _section: Section, _context: Context, /) -> AbstractAsyncContextManager[ToolSound]:
        return Unopenable()


class Working(Refusing):
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolSound]:
        yield Heard()


def installed(monkeypatch: pytest.MonkeyPatch, adapter: ToolSoundAdapter | Unfit) -> None:
    def found(_name: str, /) -> ToolSoundAdapter | Unknown | Unfit:
        return adapter

    monkeypatch.setattr(tool_sound, "tool_sound_adapter", found)


def test_a_launched_tool_plays_to_the_output_the_bridge_creates() -> None:
    assert sound_output(ToolSoundSettings()) == "aican"


def test_a_launched_tool_plays_to_the_output_whose_sound_the_bridge_takes() -> None:
    settings = ToolSoundSettings.model_validate({"pipewire": {"target": "alsa_output.usb"}})
    assert sound_output(settings) == "alsa_output.usb"


def test_a_launched_tool_is_told_no_output_when_the_bridge_takes_no_sound() -> None:
    assert sound_output(ToolSoundSettings(adapter="none")) is None


def test_the_section_of_the_adapter_is_its_table() -> None:
    settings = ToolSoundSettings.model_validate({"pipewire": {"sink": "call"}, "other": {"sink": "x"}})
    assert section_of(settings) == {"sink": "call"}


def test_the_section_of_an_adapter_with_no_table_is_empty() -> None:
    assert section_of(ToolSoundSettings()) == {}


def test_an_adapter_nobody_installs_is_not_found() -> None:
    with pytest.raises(LookupError, match="no-such-adapter"):
        _ = adapter_of(ToolSoundSettings(adapter="no-such-adapter"))


def test_an_entry_point_that_does_not_build_an_adapter_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch, Unfit(name="pipewire", value="somewhere:Anything"))
    with pytest.raises(LookupError, match="pipewire"):
        _ = adapter_of(ToolSoundSettings())


async def test_the_sound_of_the_adapter_is_entered_and_told_on_the_bus(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch, Working())
    told = Published()
    async with AsyncExitStack() as stack:
        sound = await entered(stack, ToolSoundSettings(), told)
        assert isinstance(sound, Heard)
    assert [type(event) for event in told] == [Starting, Ready, Stopped]


async def test_an_adapter_that_cannot_open_leaves_the_bridge_without_the_tools_sound(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    installed(monkeypatch, Refusing())
    told = Published()
    with caplog.at_level(logging.WARNING):
        async with AsyncExitStack() as stack:
            sound = await entered(stack, ToolSoundSettings(), told)
    assert sound is None
    assert [type(event) for event in told] == [Starting, Failed, Stopped]
    assert "the tools' sound cannot be captured: no device" in caplog.text
