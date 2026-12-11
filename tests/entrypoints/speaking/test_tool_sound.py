import logging
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from typing import TYPE_CHECKING

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.discovery import Unfit, Unknown
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_tool_sound.entries import Entry
from aican_tool_sound.ports import ToolSound, ToolSoundAdapter

from aican.configuration.settings import ToolSettings, ToolSoundSettings
from aican.entrypoints.speaking import tool_sound
from aican.entrypoints.speaking.tool_sound import (
    KINDS,
    EntrySound,
    adapter_of,
    channel_aliases,
    entered,
    entries,
    entry_of,
    section_of,
    sound_output,
)

if TYPE_CHECKING:
    from aican_kernel.problems import Problem

pytestmark = pytest.mark.anyio


class Published(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


class Heard:
    async def heard(self, entry: Entry, /) -> AsyncGenerator[bytes]:
        yield entry.value.encode()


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

    def output(self, _section: Section, _entry: Entry, /) -> str | None:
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


def tool(channel: str) -> ToolSettings:
    return ToolSettings.model_validate({"alias": channel, "command": "clock", "channel": channel})


def test_a_launched_tool_plays_to_the_output_the_bridge_creates_for_its_channel() -> None:
    assert sound_output(ToolSoundSettings(), Entry.ALARM) == "aican.alarm"


def test_a_launched_tool_plays_to_the_output_whose_sound_the_bridge_takes_for_its_channel() -> None:
    settings = ToolSoundSettings.model_validate({"pipewire": {"targets": {"programs": "alsa_output.usb"}}})
    assert sound_output(settings, Entry.PROGRAMS) == "alsa_output.usb"


def test_a_launched_tool_is_told_no_output_when_the_bridge_takes_no_sound() -> None:
    assert sound_output(ToolSoundSettings(adapter="none"), Entry.PROGRAMS) is None


def test_each_entry_plays_on_the_channel_of_its_name() -> None:
    assert {entry.value: kind.name.lower() for entry, kind in KINDS.items()} == {
        "programs": "programs",
        "alarm": "alarm",
        "notification": "notification",
    }


def test_a_tool_reaches_the_entry_of_the_channel_it_is_declared_on() -> None:
    assert entry_of((tool("programs"), tool("alarm")), "alarm") is Entry.ALARM


def test_the_tools_of_each_channel_are_known_by_their_aliases() -> None:
    clock = ToolSettings.model_validate({"alias": "Clock", "command": "clock", "channel": "alarm"})
    assert channel_aliases((tool("programs"), clock, tool("alarm"))) == {
        "programs": frozenset({"programs"}),
        "alarm": frozenset({"Clock", "alarm"}),
    }


def test_the_programs_entry_is_open_even_without_a_tool() -> None:
    assert entries(()) == (Entry.PROGRAMS,)


def test_an_alarm_or_a_notification_entry_is_open_only_for_a_tool_declared_on_it() -> None:
    assert entries((tool("notification"), tool("alarm"), tool("alarm"))) == (
        Entry.PROGRAMS,
        Entry.ALARM,
        Entry.NOTIFICATION,
    )


async def test_the_sound_of_an_entry_is_what_the_tool_sound_hears_on_it() -> None:
    assert [chunk async for chunk in EntrySound(sound=Heard(), entry=Entry.ALARM).heard()] == [b"alarm"]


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
