import re
from collections.abc import Callable
from typing import Final

import pytest
from pydantic import ValidationError

from aican.configuration.language import (
    MIX_CHANNELS,
    AcknowledgementRoute,
    PhrasingWording,
    language_pack,
    parse_language_pack,
)
from aican.configuration.settings import Language, ToolCallsSettings, UnderstandingSettings
from aican.entrypoints.control.tool_calls import tool_calls_of
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.features.control.abilities.recognize_orders.domain.direct_orders import RESUME, bridge_intents, level_intents
from aican.features.hearing.domain.approval import approves
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.domain.text import sentences_of
from aican.features.speaking.domain.text_stages import through

LANGUAGES: Final[tuple[Language, ...]] = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")
STOPPING_SOONER_THAN_THEY_END: Final[tuple[Language, ...]] = ("ar", "de", "en", "es", "hi", "it", "nl", "pt")
ANNOUNCED_COUNTS: Final = 9
TOOLS_AFTER_A_STOP: Final = frozenset({"reply", "TaskStop", "ToolSearch", "SubagentHandback"})


type RouteOf = Callable[[Language, str], str]


def test_english_is_coded_as_english() -> None:
    assert language_pack("en").code == "en"


def test_english_greets_in_english() -> None:
    assert "I'm listening." in language_pack("en").greetings


def test_english_drops_the_opening_acknowledgement_of_a_reply() -> None:
    assert through(reply_stages(language_pack("en")), "You're right, and the fix is in.").text == "The fix is in."


def test_english_describes_the_board_tool_in_english() -> None:
    assert language_pack("en").board_tool_description.startswith("Read the board")


def test_english_describes_the_play_tool_in_english() -> None:
    assert language_pack("en").play_tool_description.startswith("Play an audio file")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_claude_where_clips_must_be(language: Language) -> None:
    assert "{directories}" in language_pack(language).play_path_description


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_refused_tool(language: Language) -> None:
    assert "{tool}" in language_pack(language).refused_tool


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tool_that_waits(language: Language) -> None:
    assert "{tool}" in language_pack(language).waiting_tool


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_that_wait(language: Language) -> None:
    assert "{tools}" in language_pack(language).waiting_tools


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_which_order_ran_and_when(language: Language) -> None:
    assert set(re.findall(r"{\w+}", language_pack(language).order_ran)) == {"{time}", "{order}"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_limit_of_a_foreground_command(language: Language) -> None:
    assert "{seconds}" in language_pack(language).foreground_refusal


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_reply_tool_in_the_refusal_of_a_tool_used_before_speaking(language: Language) -> None:
    assert "reply" in language_pack(language).unannounced_refusal


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_claude_to_play_audio_files_with_the_play_tool(language: Language) -> None:
    assert " play " in language_pack(language).instructions


def tools_named(text: str) -> frozenset[str]:
    return frozenset(tool for tool in TOOLS_AFTER_A_STOP if tool in text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_stop_in_its_instructions(language: Language) -> None:
    assert tools_named(language_pack(language).instructions) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_cut_while_talking(language: Language) -> None:
    assert tools_named(language_pack(language).local_control.cut_while_talking) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_cut_while_silent(language: Language) -> None:
    assert tools_named(language_pack(language).local_control.cut_while_silent) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_claude_the_users_tools_stay_usable_after_a_stop(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).instructions


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_users_tools_after_a_cut_while_talking(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).local_control.cut_while_talking


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_users_tools_after_a_cut_while_silent(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).local_control.cut_while_silent


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_stops_and_quits_a_tool_or_a_channel_it_names(language: Language) -> None:
    orders = language_pack(language).orders
    sentences = (*orders["stop"], *orders["quit"])
    assert [sentence for sentence in sentences if "{name}" not in sentence and "{channel}" not in sentence] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_each_channel_an_outside_program_reaches(language: Language) -> None:
    channels = language_pack(language).channels
    assert sorted(channel for channel, words in channels.items() if words) == ["alarm", "notification", "programs"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_pauses_resumes_and_stops_a_channel_it_names(language: Language) -> None:
    orders = language_pack(language).orders
    named = {intent for intent, sentences in orders.items() if any("{channel}" in each for each in sentences)}
    assert named == {"stop", "HassMediaPause", "HassMediaUnpause"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_confirms_an_order_of_no_known_type(language: Language) -> None:
    assert language_pack(language).confirmations.general


def standard_intents() -> frozenset[str]:
    standards = tool_calls_of(ToolCallsSettings())["dbus"].standards
    return frozenset(order.intent for standard in standards for order in standard.orders if order.intent)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_confirms_each_standard_order_and_order_of_level_by_what_it_did(language: Language) -> None:
    assert sorted(language_pack(language).confirmations.orders) == sorted({*standard_intents(), *bridge_intents()})


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_asks_the_bridge_to_speak_louder_and_softer_without_a_name(language: Language) -> None:
    orders = language_pack(language).orders
    sentences = (*orders["speak_louder"], *orders["speak_softer"])
    assert [each for each in sentences if "{name}" in each or "{channel}" in each] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_words_several_ways_to_resume_the_conversation_without_a_name(language: Language) -> None:
    sentences = language_pack(language).orders.get(RESUME, ())
    named = [each for each in sentences if "{name}" in each or "{channel}" in each]
    assert (len(sentences) > 1, named) == (True, [])


def test_french_resumes_the_conversation_by_saying_so() -> None:
    assert language_pack("fr").confirmations.orders[RESUME].sentence == "On reprend."


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_says_when_the_voice_is_already_at_its_bound(language: Language) -> None:
    orders = language_pack(language).confirmations.orders
    assert all(orders[intent].at_limit for intent in level_intents())


def test_french_asks_the_bridge_to_speak_louder_and_softer() -> None:
    orders = language_pack("fr").orders
    assert ("parle plus fort" in orders["speak_louder"], "parle moins fort" in orders["speak_softer"]) == (True, True)


def test_french_says_what_an_order_of_level_did() -> None:
    orders = language_pack("fr").confirmations.orders
    assert (orders["speak_louder"].sentence, orders["speak_softer"].sentence) == (
        "Voix plus forte.",
        "Voix moins forte.",
    )


def test_a_confirmation_says_nothing_of_a_bound_unless_the_pack_gives_it() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").confirmations.orders["HassMediaPause"].at_limit is None


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_channel_an_order_reached_when_it_aims_at_one(language: Language) -> None:
    orders = language_pack(language).confirmations.orders
    aimed = {"stop", "HassMediaPause", "HassMediaUnpause"}
    assert {sorted(orders[order].on_channel) == ["alarm", "notification", "programs"] for order in aimed} == {True}


def test_french_says_what_an_order_did() -> None:
    orders = language_pack("fr").confirmations.orders
    assert (
        orders["HassMediaPause"].on_channel["programs"],
        orders["HassMediaUnpause"].on_channel["programs"],
        orders["stop"].on_channel["alarm"],
    ) == ("Musique en pause.", "Musique relancée.", "Alarme arrêtée.")


def test_a_confirmation_may_name_any_channel_of_the_mix_but_the_signals() -> None:
    assert {kind.name.lower() for kind in Kind} - {"signal"} == MIX_CHANNELS


def test_a_confirmation_on_a_channel_that_does_not_exist_is_refused() -> None:
    pack = MINIMAL_PACK.replace(
        'on_channel = { programs = "Music paused." }', 'on_channel = { music = "Music paused." }'
    )
    with pytest.raises(ValidationError, match="music is not a channel"):
        _ = parse_language_pack(pack, instructions="")


def test_a_pack_that_leaves_a_channel_unnamed_is_refused() -> None:
    with pytest.raises(
        ValidationError, match="the channels named are alarm, notification, programs, not alarm, music, notification"
    ):
        _ = parse_language_pack(MINIMAL_PACK.replace('programs = ["music"]', 'music = ["music"]'), instructions="")


def test_french_names_the_music_the_alarm_and_the_notification() -> None:
    channels = language_pack("fr").channels
    assert (channels["programs"][0], channels["alarm"][0], channels["notification"][0]) == (
        "musique",
        "alarme",
        "notification",
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_the_assistant_what_a_failed_order_means(language: Language) -> None:
    assert re.findall(r"{\w+}", language_pack(language).order_failed) == ["{reason}"]


def test_english_tells_an_order_that_ran_as_a_past_fact_of_the_bridge_and_no_request() -> None:
    assert language_pack("en").order_ran == (
        'These are not the user\'s words: at {time}, the bridge already carried out by itself the order "{order}", '
        "which the user had just given. It is done: do not carry it out again and do not answer it, only take it into "
        "account."
    )


def test_english_tells_a_cut_as_a_fact_and_not_as_the_words_of_the_user() -> None:
    assert language_pack("en").cut_off == (
        "These are not the user's words: the user cut you off while you were speaking, and did not hear the end of "
        "your previous answer."
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_explains_no_attribute_the_prompt_no_longer_carries(language: Language) -> None:
    assert re.findall("interrupted|order_failed", language_pack(language).instructions) == []


def test_english_says_that_claude_code_does_not_answer_in_english() -> None:
    assert language_pack("en").unanswered.startswith("Claude is not answering")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_how_to_end_a_session_held_for_a_confirmation(language: Language) -> None:
    assert "end_session" in language_pack(language).local_control.ending_held


def test_english_asks_whether_to_stop_the_work_running() -> None:
    assert language_pack("en").work_running == "Work is still running. Should everything be stopped?"


def test_english_warns_that_the_voice_is_lost_in_english() -> None:
    assert language_pack("en").voice_lost.startswith("I have lost my voice")


def test_english_says_that_the_speech_synthesizer_could_not_start_in_english() -> None:
    assert language_pack("en").voice_failed == "The speech synthesizer could not start: check it on the computer."


def test_english_says_that_the_speech_synthesizer_is_starting_in_english() -> None:
    assert language_pack("en").voice_starting == "Starting the speech synthesizer."


def test_english_says_that_it_is_ready_to_start_in_english() -> None:
    assert language_pack("en").voice_ready == "Ready to start."


def test_english_says_that_the_connection_switched_in_english() -> None:
    assert language_pack("en").transport_changed == "Connection switched."


def test_english_says_that_the_switch_of_the_connection_failed_in_english() -> None:
    assert language_pack("en").transport_failed == "The switch failed: the connection stays as it was."


def test_english_says_that_the_agent_could_not_start_in_english() -> None:
    assert language_pack("en").agent_failed == "The agent did not manage to start."


def test_a_language_file_missing_the_sentence_of_an_agent_that_could_not_start_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('agent_failed = "No agent."', ""), instructions="")


def test_english_tells_the_assistant_a_cut_is_not_the_user_s_words_in_english() -> None:
    assert language_pack("en").local_control.cut_while_talking.startswith("Not the user's words")


def test_english_tells_the_assistant_the_user_missed_the_end_of_its_reply_after_a_cut() -> None:
    assert "did not hear the end of your reply" in language_pack("en").local_control.cut_while_talking


def test_english_tells_the_assistant_a_cut_came_while_the_bridge_was_silent() -> None:
    assert "while it was silent" in language_pack("en").local_control.cut_while_silent


def test_english_tells_the_assistant_not_to_repeat_a_notification_said() -> None:
    assert "Do not repeat it" in language_pack("en").local_control.notification_said


def test_english_asks_the_assistant_to_tell_the_user_of_a_notification_never_said() -> None:
    assert "tell the user briefly" in language_pack("en").local_control.notification_missed


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_kind_of_a_notification_said_and_missed(language: Language) -> None:
    wording = language_pack(language).local_control
    assert ("{kind}" in wording.notification_said, "{kind}" in wording.notification_missed) == (True, True)


def test_english_describes_the_end_of_session_tool_in_english() -> None:
    assert language_pack("en").end_tool_description.startswith("Say goodbye")


def test_english_instructions_ask_to_hand_work_to_a_background_agent() -> None:
    assert "to a background agent" in language_pack("en").instructions


def test_default_instructions_are_written_in_the_language() -> None:
    assert "in English" in language_pack("en").instructions


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stop, can you stop?", "stop"),
        ("Can you hear me?", "presence"),
        ("Could you check the logs?", "request"),
        ("There is a glitch.", "problem"),
        ("Thanks.", "thanks"),
        ("Goodbye.", "neutral"),
        ("You did a really good job.", "compliment"),
        ("Yes, that's fine as it is.", "yes"),
        ("Yes, go on, do it.", "go_ahead"),
        ("I just had an idea…", "idea_coming"),
        ("Thank you so much for that.", "thanks"),
        ("I restarted the app.", "presence"),
        ("Let's stop here for today.", "end"),
        ("Nice work, really.", "compliment"),
        ("Great job, thanks.", "compliment"),
        ("Thanks for the help.", "thanks"),
        ("Go ahead, you can launch it.", "go_ahead"),
        ("Off you go.", "go_ahead"),
        ("Yes, that suits me.", "yes"),
        ("Exactly.", "yes"),
        ("Hang on, something just came to me.", "neutral"),
        ("We could try another tool.", "idea"),
        ("Okay, it's restarted.", "presence"),
        ("Let's stop here for now.", "end"),
        ("Let's stop here.", "end"),
        ("Hey, can you stop there?", "stop"),
        ("Okay, leave it, stop searching.", "stop"),
        ("No.", "no"),
        ("So, what's next?", "question"),
        ("Sorry, could you say that once more?", "explain"),
        ("I don't get it, can you explain it to me?", "explain"),
        ("Please leave that file as it is.", "leave_it"),
    ],
)
def test_english_words_take_the_route_of_their_meaning(
    words: str, expected: str, route_of: Callable[[Language, str], str]
) -> None:
    assert route_of("en", words) == expected


@pytest.mark.integration
@pytest.mark.parametrize(
    "words",
    [
        "I didn't say stop, you went too fast.",
        "Yes, it stopped properly.",
        "Did you have time to read the article or did you stop before?",
        "Okay, let's start with the stop.",
        "Let's leave it like that.",
        "Let's leave it.",
        "Let's stop here.",
        "No, let's leave it as it is.",
        "Don't touch that file.",
    ],
)
def test_english_words_about_stopping_do_not_stop(words: str, route_of: RouteOf) -> None:
    assert route_of("en", words) != "stop"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stop VLC.", "neutral"),
        ("You can stop it, that's fine.", "neutral"),
    ],
)
def test_english_a_request_to_stop_one_of_the_users_tools_takes_the_route_of_its_words(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("en", words) == expected


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_route_has_enough_examples(language: Language) -> None:
    assert min(len(route.examples) for route in language_pack(language).acknowledgements) >= 15


def route_names(language: Language) -> list[str]:
    return [route.name for route in language_pack(language).acknowledgements]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_the_routes_of_french(language: Language) -> None:
    assert route_names(language) == route_names("fr")


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_stop_route_stops(language: Language) -> None:
    stopping = {route.name for route in language_pack(language).acknowledgements if route.stops}
    assert stopping == {"stop"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_end_route_ends(language: Language) -> None:
    ending = {route.name for route in language_pack(language).acknowledgements if route.ends}
    assert ending == {"end"}


@pytest.mark.parametrize("language", STOPPING_SOONER_THAN_THEY_END)
def test_a_goodbye_needs_a_closer_match_than_a_stop(language: Language) -> None:
    thresholds = {route.name: route.threshold or 0.0 for route in language_pack(language).acknowledgements}
    assert thresholds["end"] > thresholds["stop"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_presence_route_greets(language: Language) -> None:
    greeting = {route.name for route in language_pack(language).acknowledgements if route.greets}
    assert greeting == {"presence"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_presence_thanks_and_compliments_are_answered_by_their_acknowledgement(language: Language) -> None:
    answered = {route.name for route in language_pack(language).acknowledgements if route.answers}
    assert answered == {"presence", "thanks", "compliment"}


@pytest.mark.integration
def test_english_asking_whether_the_assistant_still_works_is_never_closed_by_the_acknowledgement(
    route_of: RouteOf,
) -> None:
    answered = {route.name for route in language_pack("en").acknowledgements if route.answers}
    assert route_of("en", "Are you still working or am I waiting for nothing?") not in answered


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_stop_needs_a_close_match(language: Language) -> None:
    stop = next(route for route in language_pack(language).acknowledgements if route.name == "stop")
    assert stop.threshold is not None
    assert stop.threshold > UnderstandingSettings().threshold


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["presence", "end"])
def test_a_presence_or_an_end_of_session_needs_a_closer_match_than_other_routes(language: Language, name: str) -> None:
    route = next(route for route in language_pack(language).acknowledgements if route.name == name)
    assert route.threshold is not None
    assert route.threshold > UnderstandingSettings().threshold


def test_french_has_a_route_to_explain_again_and_one_to_leave_something_alone() -> None:
    assert {"explain", "leave_it"} <= set(route_names("fr"))


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["thanks", "compliment", "idea_coming", "explain", "leave_it"])
def test_a_route_often_taken_by_mistake_or_new_needs_a_closer_match_than_other_routes(
    language: Language, name: str
) -> None:
    route = next(route for route in language_pack(language).acknowledgements if route.name == name)
    assert (route.threshold or 0.0) > UnderstandingSettings().threshold


def route_sentences(language: Language, name: str) -> tuple[str, ...]:
    return next(route.sentences for route in language_pack(language).acknowledgements if route.name == name)


def test_english_acknowledges_a_stop_without_naming_what_it_stops() -> None:
    assert not [sentence for sentence in route_sentences("en", "stop") if re.search(r"everything|work", sentence)]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_route_has_acknowledgements(language: Language) -> None:
    assert all(route.sentences for route in language_pack(language).acknowledgements)


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_acknowledgement_is_one_voxtral_derails_on(language: Language) -> None:
    pack = language_pack(language)
    sentences = {sentence for route in pack.acknowledgements for sentence in route.sentences}
    neutral = {*pack.neutral_acknowledgements, *pack.neutral_question_acknowledgements}
    assert not (sentences | neutral) & {"Top.", "OK.", "Ok."}


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_neutral_acknowledgements_for_a_question(language: Language) -> None:
    assert language_pack(language).neutral_question_acknowledgements


MINIMAL_PACK = """
code = "en"
voice = "neutral_female"
unanswered = "Claude is not answering."
voice_lost = "No voice."
work_running = "Stop everything?"
refused_tool = "{tool} refused."
waiting_tool = "{tool} waits."
waiting_tools = "{tools} wait."
new_session = "New."
failed_prompt = "Failed."
compacting = "A moment."
still_compacting = "Still a moment."
compacted = "Back."
unsaid_reminder = "Say it."
unreported_reminder = "Say the result."
voice_back = "Say it again."
order_ran = "{order} ran at {time}."
order_failed = "Not run: {reason}."
cut_off = "Cut off."
foreground_refusal = "Hand it out."
unannounced_refusal = "Speak first."
command_action = "runs a command"
search_action = "searches the files"
web_action = "browses the web"
voice_starting = "Starting."
voice_failed = "Failed."
voice_ready = "Ready."
transport_changed = "Switched."
transport_failed = "Not switched."
agent_failed = "No agent."
reply_tool_description = "Speak"
reply_text_description = "Text"
end_tool_description = "End"
end_text_description = "Goodbye"
board_tool_description = "Board"
play_tool_description = "Play"
play_path_description = "Path in {directory}"
play_label_description = "Label"
stop_clip_tool_description = "Stop"
listen_tool_description = "Listen"
listen_name_description = "Name"
control_listening_tool_description = "Control"
hallucinations = ["", "you"]
hallucination_prefixes = ["subtitles by"]
approvals = ["yes", "mm-hmm"]
reply_openings = ["okay", "got it"]
reply_conjunctions = ["and", "but"]
neutral_acknowledgements = ["Okay."]
neutral_question_acknowledgements = ["Let me see."]

[orders]
stop = ["stop {name}"]
quit = ["quit {name}"]

[confirmations]
general = "Done."

[confirmations.orders.HassMediaPause]
sentence = "Paused."
on_channel = { programs = "Music paused." }

[channels]
programs = ["music"]
alarm = ["alarm"]
notification = ["notification"]

[listening]
pause = ["pause listening"]
resume = ["resume listening"]

[announcements]
none_at_work = "None at work."
at_work = ["Two at work."]
many_at_work = "Many at work."

[ending]
question = "Shall I end the session?"
yes = ["yes", "yes please"]

[local_control]
cut_while_talking = "Cut while talking."
cut_while_silent = "Cut while silent."
notification_said = "Said a {kind}."
notification_missed = "Missed a {kind}."
ending_held = "Held."

[[acknowledgements]]
name = "yes"
examples = ["Yes."]
sentences = ["Good."]

[[acknowledgements]]
name = "presence"
greets = true
examples = ["Are you there?"]
sentences = ["I'm here.", "I hear you."]
"""


def test_a_language_file_gives_its_pack_with_the_instructions() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="Be brief.").instructions == "Be brief."


def test_a_route_of_a_language_file_needs_no_threshold_and_neither_stops_nor_greets_nor_answers() -> None:
    route = parse_language_pack(MINIMAL_PACK, instructions="").acknowledgements[0]
    assert route == AcknowledgementRoute(name="yes", examples=("Yes.",), sentences=("Good.",))


def test_a_language_greets_with_the_sentences_of_the_route_that_greets() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").greetings == ("I'm here.", "I hear you.")


def test_the_hallucinations_of_a_language_file_are_a_set() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").hallucinations == frozenset({"", "you"})


def test_the_words_of_approval_of_a_language_file_are_a_set() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").approvals == frozenset({"yes", "mm-hmm"})


def test_the_words_that_confirm_the_end_of_a_session_are_a_set() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").ending.yes == frozenset({"yes", "yes please"})


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_asks_whether_to_end_the_session(language: Language) -> None:
    assert sentences_of(language_pack(language).ending.question)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_lists_the_words_that_confirm_the_end_of_a_session(language: Language) -> None:
    assert language_pack(language).ending.yes


def confirmations_of_a_mere_murmur(language: Language) -> list[str]:
    murmurs = ("hm", "hmm", "mm", "mh", "mhm", "mmh", "uh-huh", "mm-hmm")
    return [murmur for murmur in murmurs if approves(murmur, language_pack(language).ending.yes)]


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_murmur_confirms_the_end_of_a_session(language: Language) -> None:
    assert confirmations_of_a_mere_murmur(language) == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_lists_its_words_of_approval(language: Language) -> None:
    assert language_pack(language).approvals


def stops_among_approvals(language: Language, route_of: RouteOf) -> list[str]:
    return [word for word in language_pack(language).approvals if route_of(language, word) == "stop"]


@pytest.mark.integration
@pytest.mark.parametrize("language", LANGUAGES)
def test_no_word_of_approval_of_a_language_is_a_stop(language: Language, route_of: RouteOf) -> None:
    assert stops_among_approvals(language, route_of) == []


def test_a_language_file_with_an_unknown_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(
            MINIMAL_PACK.replace('voice = "neutral_female"', 'voice = "neutral_female"\nvoise = "en_female"'),
            instructions="",
        )


def test_a_language_file_missing_a_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('voice = "neutral_female"', ""), instructions="")


@pytest.mark.parametrize("line", ['transport_changed = "Switched."', 'transport_failed = "Not switched."'])
def test_a_language_file_missing_a_sentence_of_the_switch_of_transport_is_refused(line: str) -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace(line, ""), instructions="")


def test_a_route_with_an_unknown_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('name = "yes"', 'name = "yes"\nstop = true'), instructions="")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_announces_two_to_ten_tasks_at_work(language: Language) -> None:
    assert len(language_pack(language).announcements.at_work) == ANNOUNCED_COUNTS


def every_announcement(language: Language) -> list[str]:
    announcements = language_pack(language).announcements
    return [announcements.none_at_work, *announcements.at_work, announcements.many_at_work]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_announcement_of_a_language_is_its_own_sentence(language: Language) -> None:
    sentences = every_announcement(language)
    assert len(set(sentences)) == len(sentences)


def test_a_language_file_without_announcements_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('many_at_work = "Many at work."', ""), instructions="")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_is_coded_as_its_iso_639_1_code(language: Language) -> None:
    assert language_pack(language).code == language


def test_a_language_without_phrasing_leaves_the_acknowledgements_to_the_router() -> None:
    assert language_pack("en").phrasing is None


def test_a_forbidden_pattern_that_is_no_regular_expression_is_refused() -> None:
    with pytest.raises(ValidationError, match="not a regular expression"):
        _ = PhrasingWording(prompt="Acknowledge.", warm_up="Hello.", forbidden=("(unclosed",))


def test_a_phrase_that_both_pauses_and_resumes_the_listening_is_refused() -> None:
    both = MINIMAL_PACK.replace('resume = ["resume listening"]', 'resume = ["pause listening"]')
    with pytest.raises(ValidationError, match="pause listening both pauses and resumes the listening"):
        _ = parse_language_pack(both, instructions="")


@pytest.mark.parametrize("phrases", ["pause", "resume"])
def test_a_language_without_a_phrase_to_switch_the_listening_is_refused(phrases: str) -> None:
    missing = MINIMAL_PACK.replace(f'{phrases} = ["{phrases} listening"]', f"{phrases} = []")
    with pytest.raises(ValidationError, match=phrases):
        _ = parse_language_pack(missing, instructions="")


def test_the_openings_of_a_reply_are_read_from_the_language_file() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").reply_openings == ("okay", "got it")


def test_the_conjunctions_after_an_opening_are_read_from_the_language_file() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").reply_conjunctions == ("and", "but")


@pytest.mark.parametrize("phrases", ["reply_openings", "reply_conjunctions"])
def test_a_language_without_openings_or_conjunctions_of_a_reply_is_refused(phrases: str) -> None:
    missing = re.sub(rf"{phrases} = .*", f"{phrases} = []", MINIMAL_PACK)
    with pytest.raises(ValidationError, match=phrases):
        _ = parse_language_pack(missing, instructions="")


@pytest.mark.parametrize("phrases", ["reply_openings", "reply_conjunctions"])
def test_an_empty_opening_or_conjunction_of_a_reply_is_refused(phrases: str) -> None:
    empty = re.sub(rf"{phrases} = \[", f'{phrases} = ["", ', MINIMAL_PACK)
    with pytest.raises(ValidationError, match=phrases):
        _ = parse_language_pack(empty, instructions="")
