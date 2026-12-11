from dataclasses import replace
from typing import Final

import pytest
from aican_transport.received import Speaker, SpeakerJoined, SpeakerLeft, Speaking, TransmissionEnded
from aican_transport_livekit.domain.call import (
    NOT_YET_CALLED,
    Call,
    Command,
    Connected,
    Decrypted,
    Deliver,
    Entered,
    Event,
    Gone,
    Interrupted,
    Line,
    Listen,
    Lost,
    Muted,
    Published,
    Refuse,
    SayFailed,
    SayReady,
    Subscribe,
    Subscribed,
    Talking,
    Track,
    Undecryptable,
    Unsubscribed,
    lost,
    may_hear,
    may_send,
    step,
)

MARC: Final = Speaker(id="phone", name="Marc")
STRANGER: Final = Speaker(id="stranger", name="Stranger")
VOICE: Final = Track(id="TR_1", speaker=MARC, audio=True, encrypted=True)
IN_CLEAR: Final = replace(VOICE, encrypted=False)
CAMERA: Final = replace(VOICE, audio=False)
UP: Final = Call(line=Line.UP, proved=frozenset())
DOWN: Final = Call(line=Line.DOWN, proved=frozenset())
HEARING: Final = Call(line=Line.UP, proved=frozenset({"phone"}))
LOST: Final = Lost(reason="SERVER_SHUTDOWN")
REFUSED_IN_CLEAR: Final = Refuse(speaker=MARC, reason="its track is not encrypted")
WITHOUT_THE_KEY: Final = Undecryptable(speaker=MARC, reason="DECRYPTION_FAILED")


def commands(call: Call, event: Event) -> tuple[Command, ...]:
    return step(call, event)[1]


def after(call: Call, event: Event) -> Call:
    return step(call, event)[0]


def test_a_call_not_yet_made_sends_nothing() -> None:
    assert not may_send(NOT_YET_CALLED)


def test_nobody_is_heard_before_the_call() -> None:
    assert not may_hear(NOT_YET_CALLED, MARC)


@pytest.mark.parametrize("call", [NOT_YET_CALLED, DOWN])
def test_a_connection_is_said_ready(call: Call) -> None:
    assert commands(call, Connected()) == (SayReady(),)


def test_a_connection_already_up_is_not_said_again() -> None:
    assert commands(UP, Connected()) == ()


@pytest.mark.parametrize("call", [NOT_YET_CALLED, DOWN, UP])
def test_a_connection_lets_the_voice_out(call: Call) -> None:
    assert may_send(after(call, Connected()))


def test_an_interruption_is_said_failed() -> None:
    assert commands(UP, Interrupted()) == (SayFailed(reason="interrupted"),)


def test_an_interruption_holds_the_voice() -> None:
    assert not may_send(after(UP, Interrupted()))


def test_an_interruption_forgets_nobody() -> None:
    assert may_hear(after(HEARING, Interrupted()), MARC)


@pytest.mark.parametrize("call", [NOT_YET_CALLED, UP])
def test_a_lost_call_is_said_failed_with_its_reason(call: Call) -> None:
    assert commands(call, LOST) == (SayFailed(reason="SERVER_SHUTDOWN"),)


@pytest.mark.parametrize("event", [Interrupted(), LOST])
def test_a_call_already_down_is_not_said_failed_again(event: Event) -> None:
    assert commands(DOWN, event) == ()


def test_a_lost_call_holds_the_voice() -> None:
    assert not may_send(after(UP, LOST))


def test_a_lost_call_forgets_who_holds_the_key() -> None:
    assert not may_hear(after(HEARING, LOST), MARC)


def test_losing_a_call_is_the_step_of_a_lost_call() -> None:
    assert lost(HEARING, "SERVER_SHUTDOWN") == step(HEARING, LOST)


def test_an_encrypted_voice_is_subscribed_to() -> None:
    assert commands(UP, Published(track=VOICE)) == (Subscribe(track=VOICE),)


def test_an_encrypted_voice_is_listened_to() -> None:
    assert commands(UP, Subscribed(track=VOICE)) == (Listen(track=VOICE),)


@pytest.mark.parametrize("event", [Published(track=IN_CLEAR), Subscribed(track=IN_CLEAR)])
def test_a_voice_in_clear_is_refused(event: Event) -> None:
    assert commands(UP, event) == (REFUSED_IN_CLEAR,)


@pytest.mark.parametrize("event", [Published(track=CAMERA), Subscribed(track=CAMERA)])
def test_what_is_not_a_voice_is_left_alone(event: Event) -> None:
    assert commands(UP, event) == ()


@pytest.mark.parametrize("event", [Published(track=VOICE), Subscribed(track=VOICE), Entered(speaker=MARC)])
def test_nobody_is_heard_for_being_there(event: Event) -> None:
    assert not may_hear(after(UP, event), MARC)


def test_a_speaker_whose_sound_the_key_decrypts_is_heard() -> None:
    assert may_hear(after(UP, Decrypted(speaker=MARC)), MARC)


def test_a_speaker_is_not_heard_for_the_key_of_another() -> None:
    assert not may_hear(after(UP, Decrypted(speaker=MARC)), STRANGER)


def test_two_speakers_holding_the_key_are_both_heard() -> None:
    assert may_hear(after(HEARING, Decrypted(speaker=STRANGER)), MARC)


@pytest.mark.parametrize("event", [WITHOUT_THE_KEY, Unsubscribed(speaker=MARC), Gone(speaker=MARC)])
def test_a_speaker_is_heard_no_more_without_the_key_the_track_or_the_room(event: Event) -> None:
    assert not may_hear(after(HEARING, event), MARC)


def test_a_speaker_without_the_key_is_refused_with_the_reason() -> None:
    assert commands(UP, WITHOUT_THE_KEY) == (Refuse(speaker=MARC, reason="DECRYPTION_FAILED"),)


def test_a_speaker_without_the_key_silences_nobody_else() -> None:
    assert may_hear(after(HEARING, Undecryptable(speaker=STRANGER, reason="MISSING_KEY")), MARC)


def test_the_key_decrypting_a_sound_is_not_told() -> None:
    assert commands(UP, Decrypted(speaker=MARC)) == ()


def test_a_speaker_who_enters_is_told() -> None:
    assert commands(UP, Entered(speaker=MARC)) == (Deliver(item=SpeakerJoined(speaker=MARC)),)


def test_a_speaker_who_leaves_is_told() -> None:
    assert commands(UP, Gone(speaker=MARC)) == (Deliver(item=SpeakerLeft(speaker=MARC)),)


@pytest.mark.parametrize("event", [Muted(speaker=MARC), Unsubscribed(speaker=MARC)])
def test_a_heard_speaker_who_falls_silent_ends_a_transmission(event: Event) -> None:
    assert commands(HEARING, event) == (Deliver(item=TransmissionEnded(speaker=MARC)),)


def test_a_heard_speaker_who_talks_is_told() -> None:
    assert commands(HEARING, Talking(speaker=MARC)) == (Deliver(item=Speaking(speaker=MARC)),)


@pytest.mark.parametrize("event", [Muted(speaker=MARC), Unsubscribed(speaker=MARC), Talking(speaker=MARC)])
def test_nothing_is_told_of_the_voice_of_a_speaker_not_heard(event: Event) -> None:
    assert commands(UP, event) == ()


@pytest.mark.parametrize("event", [Muted(speaker=MARC), Talking(speaker=MARC), Published(track=IN_CLEAR)])
def test_a_heard_speaker_stays_heard(event: Event) -> None:
    assert may_hear(after(HEARING, event), MARC)
