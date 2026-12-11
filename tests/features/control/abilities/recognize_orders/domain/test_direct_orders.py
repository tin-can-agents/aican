from dataclasses import replace
from typing import Final

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    LevelOrder,
    Named,
    NotAnOrder,
    OnChannel,
    Order,
    Recognition,
    Resume,
    Unnamed,
    Unrunnable,
    bridge_intents,
    level_intents,
    level_order,
    names_of,
    recognized,
    words_of,
)
from aican.features.control.abilities.recognize_orders.domain.repertoire import Declared, Repertoire, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.undoing import Inverse
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    ONE_VALUE,
    PLAYER,
    ROOT,
    STANDARDS,
    call,
    command,
    order,
    volume,
    volume_read,
)

PAUSE: Final = command(f"{PLAYER}.Pause")
PLAY: Final = command(f"{PLAYER}.Play")
STOP: Final = command(f"{PLAYER}.Stop")
PLAY_PAUSE: Final = command(f"{PLAYER}.PlayPause")
QUIT: Final = command(f"{ROOT}.Quit")
RESET: Final = command("org.example.Timer.Reset")
PLAYER_TOOL: Final = ToolCommands(
    alias="Player",
    commands=(
        PAUSE,
        PLAY,
        STOP,
        PLAY_PAUSE,
        command(f"{PLAYER}.Seek", {"required": ["Offset"]}),
        QUIT,
        volume(),
        volume_read(),
        command("launch", orderable=False),
        command(f"{PLAYER}.Previous", ONE_VALUE),
    ),
    auto={},
    undo={},
    orders={},
)
TIMER_TOOL: Final = ToolCommands(alias="Timer", commands=(RESET,), auto={}, undo={}, orders={})
TOOLS: Final = (PLAYER_TOOL, TIMER_TOOL)
READING_TOOL: Final = ToolCommands(
    alias="Player", commands=(command(f"{PLAYER}.GetPosition", orderable=False),), auto={}, undo={}, orders={}
)


def intent(name: str, tool: str, *slots: tuple[str, float]) -> Intent:
    return Intent(channel=None, name=name, tool=tool, slots=slots)


def heard_as(text: str, intent: Intent | None, tools: tuple[ToolCommands, ...]) -> Recognition:
    return recognized(text, intent, Repertoire(tools=tools, standards=STANDARDS))


def test_words_are_lower_case_without_punctuation() -> None:
    assert words_of("VLC, Pause!") == "vlc pause"


def test_a_title_in_snake_case_is_said_as_words() -> None:
    assert words_of("start_the_stopwatch") == "start the stopwatch"


def test_a_title_in_camel_case_is_said_as_words() -> None:
    assert words_of("PlayPause") == "play pause"


def test_the_alias_and_the_title_of_a_command_without_arguments_is_an_order() -> None:
    assert heard_as("Player, play pause.", None, TOOLS) == order("Player", PLAY_PAUSE)


def auto_on(tool: ToolCommands, *names: str) -> ToolCommands:
    return replace(tool, auto=dict.fromkeys(names, True))


def auto_off(tool: ToolCommands, *names: str) -> ToolCommands:
    return replace(tool, auto=dict.fromkeys(names, False))


def test_a_command_outside_every_standard_cannot_be_undone() -> None:
    assert heard_as("Timer reset", None, (auto_on(TIMER_TOOL, "org.example.Timer.Reset"),)) == order("Timer", RESET)


def test_stopping_a_player_cannot_be_undone() -> None:
    assert heard_as("Player stop", None, TOOLS) == order("Player", STOP)


def test_a_command_that_takes_arguments_is_not_an_order_by_its_title() -> None:
    assert heard_as("Player seek", None, TOOLS) == NotAnOrder()


def test_a_launch_is_not_an_order_by_its_title() -> None:
    assert heard_as("Player launch", None, TOOLS) == NotAnOrder()


def test_a_title_without_the_alias_is_not_an_order() -> None:
    assert heard_as("pause", None, TOOLS) == NotAnOrder()


def test_a_sentence_nothing_recognises_is_not_an_order() -> None:
    assert heard_as("what time is it", None, TOOLS) == NotAnOrder()


def test_an_intent_of_the_standard_runs_its_command_on_the_named_tool() -> None:
    assert heard_as("pause the player", intent("HassMediaPause", "Player"), TOOLS) == order("Player", PAUSE)


def test_quitting_set_auto_closes_the_application_and_cannot_be_undone() -> None:
    assert heard_as("quit the player", intent("quit", "Player"), (auto_on(PLAYER_TOOL, f"{ROOT}.Quit"),)) == order(
        "Player", QUIT
    )


def test_a_volume_in_percent_is_written_as_a_fraction() -> None:
    assert heard_as(
        "set the player to 30 %", intent("HassSetVolume", "Player", ("volume_level", 30.0)), TOOLS
    ) == replace(order("Player", volume()), call=call(volume(), {"value": 0.3}))


def test_a_volume_without_its_level_is_not_runnable() -> None:
    assert heard_as("set the player volume", intent("HassSetVolume", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassSetVolume", reason="volume_level was not heard"
    )


def test_an_intent_the_named_tool_has_no_accepted_command_for_is_not_runnable() -> None:
    assert heard_as("next on the player", intent("HassMediaNext", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassMediaNext", reason=f"Player has no accepted command {PLAYER}.Next"
    )


def test_an_intent_whose_command_takes_something_else_is_not_runnable() -> None:
    assert heard_as("previous on the player", intent("HassMediaPrevious", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassMediaPrevious", reason="Player does not run HassMediaPrevious as the standard says"
    )


def test_an_intent_outside_the_standards_is_not_runnable() -> None:
    assert heard_as("turn off the player", intent("HassTurnOff", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassTurnOff", reason="no standard order is HassTurnOff"
    )


def test_an_intent_naming_an_unknown_tool_is_not_runnable() -> None:
    assert heard_as("pause the radio", intent("HassMediaPause", "Radio"), TOOLS) == Unrunnable(
        alias="Radio", intent="HassMediaPause", reason="no tool is named Radio"
    )


def test_the_title_of_a_command_wins_over_an_intent() -> None:
    assert heard_as("Player stop", intent("HassMediaPause", "Player"), TOOLS) == order("Player", STOP)


def test_a_tool_is_named_in_the_domains_of_the_standards_it_follows() -> None:
    assert names_of(Repertoire(tools=TOOLS, standards=STANDARDS)) == (
        Named(alias="Player", domains=("media_player",)),
        Named(alias="Timer", domains=()),
    )


def unnamed(name: str, *slots: tuple[str, float]) -> Intent:
    return Intent(channel=None, name=name, tool=None, slots=slots)


def test_an_intent_said_without_a_name_is_an_unnamed_order() -> None:
    assert heard_as("pause", unnamed("HassMediaPause"), TOOLS) == Unnamed(intent="HassMediaPause", slots=())


def test_an_unnamed_order_keeps_what_was_heard() -> None:
    assert heard_as("volume at 30 %", unnamed("HassSetVolume", ("volume_level", 30.0)), TOOLS) == Unnamed(
        intent="HassSetVolume", slots=(("volume_level", 30.0),)
    )


def test_an_intent_said_with_a_channel_is_an_order_aimed_at_that_channel() -> None:
    heard = Intent(name="HassMediaPause", tool=None, channel="programs", slots=())
    assert heard_as("pause the music", heard, TOOLS) == OnChannel(intent="HassMediaPause", channel="programs", slots=())


def test_an_order_that_cannot_be_undone_may_be_aimed_at_a_channel() -> None:
    heard = Intent(name="stop", tool=None, channel="alarm", slots=())
    assert heard_as("stop the alarm", heard, TOOLS) == OnChannel(intent="stop", channel="alarm", slots=())


def test_the_name_of_a_tool_narrows_an_order_aimed_at_a_channel() -> None:
    heard = Intent(name="HassMediaPause", tool="Player", channel="programs", slots=())
    assert isinstance(heard_as("pause the music of the Player", heard, TOOLS), Order)


def test_an_order_that_cannot_be_undone_is_never_unnamed() -> None:
    assert heard_as("stop", unnamed("stop"), TOOLS) == NotAnOrder()


def test_an_unnamed_intent_outside_the_standards_is_not_an_order() -> None:
    assert heard_as("turn off", unnamed("HassTurnOff"), TOOLS) == NotAnOrder()


def test_an_unnamed_intent_of_a_standard_no_tool_follows_is_not_an_order() -> None:
    assert heard_as("pause", unnamed("HassMediaPause"), (TIMER_TOOL,)) == NotAnOrder()


def test_a_tool_follows_the_order_of_a_standard_only_with_its_command() -> None:
    root_only = ToolCommands(alias="Player", commands=(QUIT,), auto={}, undo={}, orders={})
    assert heard_as("pause", unnamed("HassMediaPause"), (root_only,)) == NotAnOrder()


def test_speaking_louder_moves_the_voice_up() -> None:
    assert level_order("speak_louder") == LevelOrder(intent="speak_louder", channel="voice", louder=True)


def test_speaking_softer_moves_the_voice_down() -> None:
    assert level_order("speak_softer") == LevelOrder(intent="speak_softer", channel="voice", louder=False)


def test_an_order_to_a_tool_is_no_order_of_level() -> None:
    assert level_order("HassMediaPause") is None


def test_the_orders_of_level_are_speaking_louder_and_softer() -> None:
    assert level_intents() == {"speak_louder", "speak_softer"}


def test_an_order_of_level_heard_with_a_channel_still_aims_at_its_own() -> None:
    heard = Intent(name="speak_louder", tool=None, channel="programs", slots=())
    assert heard_as("speak louder", heard, ()) == OnChannel(intent="speak_louder", channel="voice", slots=())


def test_resuming_the_conversation_is_an_order_to_the_bridge_without_a_tool() -> None:
    assert heard_as("let's resume the conversation", unnamed("resume"), ()) == Resume()


def test_resuming_the_conversation_heard_with_a_channel_is_still_an_order_to_the_bridge() -> None:
    heard = Intent(name="resume", tool=None, channel="programs", slots=())
    assert heard_as("resume the music", heard, TOOLS) == Resume()


def test_the_orders_to_the_bridge_are_speaking_louder_and_softer_and_resuming() -> None:
    assert bridge_intents() == {"speak_louder", "speak_softer", "resume"}


def test_a_command_outside_every_standard_said_by_its_title_is_not_an_order() -> None:
    assert heard_as("Timer reset", None, TOOLS) == NotAnOrder()


def test_quitting_said_by_its_title_is_not_an_order() -> None:
    assert heard_as("Player quit", None, TOOLS) == NotAnOrder()


def test_quitting_heard_as_an_intent_is_not_an_order() -> None:
    assert heard_as("quit the player", intent("quit", "Player"), TOOLS) == NotAnOrder()


def test_a_default_set_not_to_auto_said_by_its_title_is_not_an_order() -> None:
    assert heard_as("Player stop", None, (auto_off(PLAYER_TOOL, f"{PLAYER}.Stop"),)) == NotAnOrder()


def test_a_default_set_not_to_auto_heard_as_an_intent_is_not_an_order() -> None:
    tools = (auto_off(PLAYER_TOOL, f"{PLAYER}.Pause"),)
    assert heard_as("pause the player", intent("HassMediaPause", "Player"), tools) == NotAnOrder()


def test_a_default_set_not_to_auto_from_every_tool_is_no_unnamed_order() -> None:
    tools = (auto_off(PLAYER_TOOL, f"{PLAYER}.Pause"),)
    assert heard_as("pause", unnamed("HassMediaPause"), tools) == NotAnOrder()


def test_a_command_that_reads_a_value_is_not_an_order_even_set_auto() -> None:
    tool = auto_on(READING_TOOL, f"{PLAYER}.GetPosition")
    assert heard_as("Player get position", None, (tool,)) == NotAnOrder()


def test_a_default_set_to_auto_still_runs() -> None:
    tools = (auto_on(PLAYER_TOOL, f"{PLAYER}.Stop"),)
    assert heard_as("Player stop", None, tools) == heard_as("Player stop", None, TOOLS)


def test_an_order_the_named_tool_cannot_undo_is_no_unnamed_order() -> None:
    tools = (auto_off(PLAYER_TOOL, f"{PLAYER}.Play"),)
    assert heard_as("pause", unnamed("HassMediaPause"), tools) == NotAnOrder()


def test_an_order_the_tool_cannot_undo_still_runs_when_it_is_named() -> None:
    tools = (auto_off(PLAYER_TOOL, f"{PLAYER}.Play"),)
    assert heard_as("pause the player", intent("HassMediaPause", "Player"), tools) == replace(
        order("Player", PAUSE), undo=None
    )


def test_a_declared_inverse_undoes_an_order_outside_the_standards() -> None:
    tool = replace(auto_on(TIMER_TOOL, RESET.name), undo={RESET.name: RESET.name})
    assert heard_as("Timer reset", None, (tool,)) == replace(
        order("Timer", RESET), undo=Inverse(call=order("Timer", RESET).call)
    )


def test_a_declared_inverse_does_not_take_the_name_off_an_order() -> None:
    tool = replace(auto_on(TIMER_TOOL, RESET.name), undo={RESET.name: RESET.name})
    assert heard_as("reset", None, (tool,)) == NotAnOrder()


def test_a_declared_inverse_does_not_take_the_name_off_a_stop() -> None:
    tool = replace(PLAYER_TOOL, undo={STOP.name: PLAY.name})
    assert heard_as("stop", unnamed("stop"), (tool,)) == NotAnOrder()


HUSH: Final = command("hush")
TALK: Final = command("talk")
LOUDNESS: Final = command("loudness", {"type": "object", "required": ["percent"]})
SPEAKER: Final = ToolCommands(
    alias="Speaker",
    commands=(HUSH, TALK, LOUDNESS),
    auto={HUSH.name: True, TALK.name: True, LOUDNESS.name: True},
    undo={},
    orders={
        f"{PLAYER}.Pause": Declared(command="hush", scale=None),
        f"{PLAYER}.Play": Declared(command="talk", scale=None),
        f"{PLAYER}.Volume.Set": Declared(command="loudness", scale=1.0),
    },
)
LOUDER: Final = intent("HassSetVolume", "Speaker", ("volume_level", 30.0))


def test_a_declared_order_of_a_standard_runs_the_command_of_the_tool() -> None:
    assert heard_as("pause the speaker", intent("HassMediaPause", "Speaker"), (SPEAKER,)) == Order(
        alias="Speaker",
        command="hush",
        intent="HassMediaPause",
        call=call(HUSH),
        undo=Inverse(call=call(TALK)),
    )


def test_a_declared_order_is_said_by_its_title_too() -> None:
    assert heard_as("Speaker hush", None, (SPEAKER,)) == heard_as(
        "pause the speaker", intent("HassMediaPause", "Speaker"), (SPEAKER,)
    )


def test_a_declared_order_said_without_a_name_is_an_unnamed_order() -> None:
    assert heard_as("pause", unnamed("HassMediaPause"), (SPEAKER,)) == Unnamed(intent="HassMediaPause", slots=())


def test_an_order_no_setting_declares_needs_the_name_of_the_tool() -> None:
    tool = replace(SPEAKER, orders={})
    assert heard_as("pause", unnamed("HassMediaPause"), (tool,)) == NotAnOrder()


def test_a_declared_order_is_run_only_when_its_command_is_set_to_auto() -> None:
    tool = replace(SPEAKER, auto={})
    assert heard_as("pause the speaker", intent("HassMediaPause", "Speaker"), (tool,)) == NotAnOrder()


def test_a_declared_order_whose_command_the_tool_lacks_is_not_runnable() -> None:
    tool = replace(SPEAKER, commands=())
    assert heard_as("pause the speaker", intent("HassMediaPause", "Speaker"), (tool,)) == Unrunnable(
        alias="Speaker", intent="HassMediaPause", reason=f"Speaker has no accepted command {PLAYER}.Pause"
    )


def test_a_declared_volume_is_given_in_the_parameter_and_on_the_scale_of_the_tool() -> None:
    assert heard_as("speaker at 30 %", LOUDER, (SPEAKER,)) == Order(
        alias="Speaker",
        command="loudness",
        intent="HassSetVolume",
        call=call(LOUDNESS, {"percent": 30.0}),
        undo=None,
    )


def test_a_declared_volume_without_a_scale_keeps_that_of_the_standard() -> None:
    orders = {f"{PLAYER}.Volume.Set": Declared(command="loudness", scale=None)}
    heard = heard_as("speaker at 30 %", LOUDER, (replace(SPEAKER, orders=orders),))
    assert isinstance(heard, Order)
    assert heard.call.arguments == {"percent": 0.3}


def test_a_declared_volume_whose_command_takes_nothing_is_not_runnable() -> None:
    orders = {f"{PLAYER}.Volume.Set": Declared(command="hush", scale=None)}
    assert heard_as("speaker at 30 %", LOUDER, (replace(SPEAKER, orders=orders),)) == Unrunnable(
        alias="Speaker", intent="HassSetVolume", reason="Speaker does not run HassSetVolume as the standard says"
    )


def test_a_declared_order_names_the_tool_in_the_domain_of_its_standard() -> None:
    assert names_of(Repertoire(tools=(SPEAKER,), standards=STANDARDS)) == (
        Named(alias="Speaker", domains=("media_player",)),
    )
