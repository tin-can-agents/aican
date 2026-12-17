from contextlib import AsyncExitStack
from dataclasses import replace
from typing import Final

import pytest
from aican_kernel.bus import Bus
from aican_local_control.choices import SwitchedTo, TransportChoice
from anyio import create_memory_object_stream
from anyio.streams.memory import MemoryObjectSendStream

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.settings import Settings
from aican.entrypoints.control.local import Local, Ordering, entered_local, open_listeners, rebuilt_local
from aican.entrypoints.control.orders import AskedOfTheConversation
from aican.entrypoints.control.tools import STATE_FILE, declared_tools
from aican.entrypoints.running import Running
from aican.entrypoints.side_channels import RunTold
from aican.features.control.abilities.authorize_tools.domain.authorization import acceptance, signature
from aican.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from aican.features.control.abilities.recognize_orders.domain.repertoire import Declared
from aican.features.control.abilities.take_orders.domain.orders import Refused
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Hints, Sheet
from aican.features.control.implementation.sheet_document import sheet_document
from aican.features.conversation.domain.turn_taking import Event, NotificationAsked
from tests.entrypoints.conftest import SettingsOf

pytestmark = pytest.mark.anyio

PAUSE: Final = "org.mpris.MediaPlayer2.Player.Pause"
TOOLS: Final = [{"alias": "player", "command": "player", "auto": {PAUSE: False}}]
NO_BUS: Final = "unix:path=/nonexistent/bus"
CHANGED: Final[dict[str, object]] = {"no_such_key": 1}


@pytest.fixture(autouse=True)
def no_session_bus(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", NO_BUS)


def english() -> LanguagePack:
    return language_pack("en")


def wordless() -> LanguagePack:
    return english().model_copy(update={"orders": {}})


def accepted(settings: Settings, hints: Hints = NO_HINTS) -> Settings:
    command = Command(
        name=PAUSE,
        title="Pause",
        description="",
        input_schema=NO_INPUT,
        hints=hints,
        action={
            "kind": "dbus-method",
            "destination": "org.mpris.MediaPlayer2.player",
            "path": "/org/mpris/MediaPlayer2",
            "interface": "org.mpris.MediaPlayer2.Player",
            "member": "Pause",
            "signature": "",
            "returns": "",
        },
    )
    directory = settings.command_sheets.directory
    directory.mkdir(parents=True, exist_ok=True)
    (tool,) = declared_tools(settings)
    LedgerFile(directory / STATE_FILE).save(
        {tool.alias: acceptance(tool, None, (signature(command.name, command.input_schema),))}
    )
    _ = (directory / f"{tool.alias}.json").write_text(
        sheet_document(Sheet(alias=tool.alias, source="dbus", tried=(), commands=(command,))), encoding="utf-8"
    )
    return settings


def asked_of(sending: MemoryObjectSendStream[Event]) -> Ordering:
    return Ordering(bridge=AskedOfTheConversation(events=sending), choose=switching_to)


async def notified(settings: Settings, kind: str) -> tuple[Refused | None, list[Event]]:
    sending, receiving = create_memory_object_stream[Event](4)
    with sending, receiving:
        async with AsyncExitStack() as adapters:
            local = await entered_local(adapters, asked_of(sending), running(settings), english(), Bus(buffer=16))
            refused = local.orders.notify("Tea is ready.", kind)
            return refused, [receiving.receive_nowait() for _ in range(receiving.statistics().current_buffer_used)]


def running(settings: Settings) -> Running:
    return Running(settings=settings, told=RunTold(hearing={}, speech={}, assistant={}), unanswered_after=1.0)


async def switching_to(name: str) -> TransportChoice:
    return SwitchedTo(transport=name)


async def chosen(settings: Settings, name: str) -> TransportChoice:
    sending, receiving = create_memory_object_stream[Event](4)
    with sending, receiving:
        async with AsyncExitStack() as adapters:
            local = await entered_local(adapters, asked_of(sending), running(settings), english(), Bus(buffer=16))
            return await local.orders.choose_transport(name)


async def test_a_program_choosing_the_transport_reaches_the_bridge(settings_of: SettingsOf) -> None:
    assert await chosen(settings_of(), "pipewire") == SwitchedTo(transport="pipewire")


async def test_a_program_may_still_order_once_the_transport_can_be_chosen(settings_of: SettingsOf) -> None:
    sending, receiving = create_memory_object_stream[Event](4)
    with sending, receiving:
        async with AsyncExitStack() as adapters:
            local = await entered_local(adapters, asked_of(sending), running(settings_of()), english(), Bus(buffer=16))
            local.orders.cut()
            local.orders.pause()
            local.orders.resume()
            assert receiving.statistics().current_buffer_used == 3


async def test_a_program_may_have_the_kinds_of_notification_of_the_settings_said(settings_of: SettingsOf) -> None:
    settings = settings_of(
        local_control={"notifications": {"timer": 60.0}, "uninterruptible": ["timer"], "uninterruptible_for": 3.0}
    )
    assert await notified(settings, "timer") == (
        None,
        [NotificationAsked(sentence="Tea is ready.", kind="timer", expires_after=60.0, uninterruptible_for=3.0)],
    )


async def test_a_notification_that_may_be_interrupted_is_from_its_start(settings_of: SettingsOf) -> None:
    settings = settings_of(local_control={"notifications": {"mail": 60.0}, "uninterruptible": []})
    _, asked = await notified(settings, "mail")
    assert asked == [
        NotificationAsked(sentence="Tea is ready.", kind="mail", expires_after=60.0, uninterruptible_for=0.0)
    ]


async def reloaded(
    running_settings: Settings, loaded: Settings, language: LanguagePack, *, listening: bool = False
) -> tuple[Settings, Local]:
    sending, receiving = create_memory_object_stream[Event](4)
    bus = Bus(buffer=16)
    with sending, receiving:
        async with AsyncExitStack() as adapters:
            local = await entered_local(adapters, asked_of(sending), running(running_settings), language, bus)
            if listening:
                await open_listeners(local, running_settings, bus)
            return await rebuilt_local(local, language, running_settings, loaded, bus), local


async def repertoire_of(settings: Settings) -> list[tuple[str, list[tuple[str, bool]], bool | None]]:
    _, local = await reloaded(settings, settings, wordless())
    return [
        (tool.alias, [(each.name, each.orderable) for each in tool.commands], tool.auto.get(PAUSE))
        for tool in local.repertoire.tools
    ]


async def test_the_repertoire_holds_the_inverses_the_configuration_declares(settings_of: SettingsOf) -> None:
    settings = settings_of(tools=[{"alias": "lamp", "command": "lamp", "undo": {"on": "off"}}])
    _, local = await reloaded(settings, settings, wordless())
    assert [tool.undo for tool in local.repertoire.tools] == [{"on": "off"}]


async def test_the_repertoire_holds_the_accepted_commands_of_each_declared_tool(settings_of: SettingsOf) -> None:
    settings = accepted(settings_of(tools=TOOLS))
    assert await repertoire_of(settings) == [("player", [(PAUSE, True)], False)]


async def test_a_command_that_only_reads_is_never_an_order(settings_of: SettingsOf) -> None:
    settings = accepted(settings_of(tools=TOOLS), replace(NO_HINTS, read_only=True))
    assert await repertoire_of(settings) == [("player", [(PAUSE, False)], False)]


async def test_the_repertoire_holds_the_orders_of_a_standard_the_configuration_declares(
    settings_of: SettingsOf,
) -> None:
    orders = {PAUSE: "hush", "Volume.Set": {"command": "loudness", "scale": 1.0}}
    settings = settings_of(tools=[{"alias": "lamp", "command": "lamp", "orders": orders}])
    _, local = await reloaded(settings, settings, wordless())
    assert [tool.orders for tool in local.repertoire.tools] == [
        {PAUSE: Declared(command="hush", scale=None), "Volume.Set": Declared(command="loudness", scale=1.0)}
    ]


async def test_a_tool_never_accepted_brings_no_command(settings_of: SettingsOf) -> None:
    assert await repertoire_of(settings_of(tools=TOOLS)) == [("player", [], False)]


async def test_the_orders_are_left_alone_when_no_adapter_changed(settings_of: SettingsOf) -> None:
    settings = settings_of()
    taken, _ = await reloaded(settings, settings, english())
    assert taken == settings


async def test_the_adapters_of_the_orders_are_rebuilt_when_they_changed(settings_of: SettingsOf) -> None:
    before = settings_of(
        local_control={"adapter": "before"},
        tool_watch={"adapter": "before"},
        grammar={"adapter": "before"},
        tool_calls={"dbus": {"timeout": 1.0}},
    )
    after = settings_of(local_control={"adapter": "none"})
    taken, _ = await reloaded(before.model_copy(update={"grammar": after.grammar}), after, wordless())
    assert taken == after


async def reloaded_once_closed(before: Settings, after: Settings) -> Settings:
    sending, receiving = create_memory_object_stream[Event](4)
    bus = Bus(buffer=16)
    with sending, receiving:
        async with AsyncExitStack() as adapters:
            local = await entered_local(adapters, asked_of(sending), running(before), english(), bus)
        return await rebuilt_local(local, english(), before, after, bus)


async def test_adapters_of_the_orders_that_cannot_start_leave_the_running_ones(settings_of: SettingsOf) -> None:
    before = accepted(settings_of(tools=TOOLS, local_control={"adapter": "dbus"}))
    after = settings_of(
        tools=TOOLS,
        local_control={"adapter": "none"},
        tool_watch={"dbus": CHANGED},
        grammar={"hassil": CHANGED},
        tool_calls={"dbus": CHANGED},
    )
    assert await reloaded_once_closed(before, after) == before


async def test_adapters_of_the_orders_that_are_not_installed_leave_the_running_ones(settings_of: SettingsOf) -> None:
    before = settings_of()
    missing = {"adapter": "missing"}
    after = settings_of(
        local_control=missing, tool_watch=missing, grammar=missing, tool_calls={"adapters": ["missing"]}
    )
    taken, _ = await reloaded(before, after, english())
    assert taken == before


async def test_the_listeners_that_cannot_start_leave_the_bridge_without_them(
    settings_of: SettingsOf, caplog: pytest.LogCaptureFixture
) -> None:
    settings = accepted(settings_of(tools=TOOLS, local_control={"adapter": "dbus"}))
    _ = await reloaded(settings, settings, wordless(), listening=True)
    assert [record.getMessage().partition(":")[0] for record in caplog.records if record.levelname == "WARNING"] == [
        "local control is off",
        "watched tools",
    ]


async def test_a_grammar_without_a_word_to_recognise_needs_no_rebuilding(settings_of: SettingsOf) -> None:
    after = settings_of(grammar={"hassil": CHANGED})
    taken, _ = await reloaded(settings_of(), after, wordless())
    assert taken == after
