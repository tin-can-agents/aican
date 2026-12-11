from functools import reduce
from itertools import pairwise
from typing import Final

from aican_transport.received import Speaker
from aican_transport_livekit.domain.call import (
    NOT_YET_CALLED,
    Call,
    Command,
    Connected,
    Decrypted,
    Entered,
    Event,
    Gone,
    Interrupted,
    Listen,
    Lost,
    Muted,
    Published,
    SayFailed,
    SayReady,
    Subscribe,
    Subscribed,
    Talking,
    Track,
    Undecryptable,
    Unsubscribed,
    may_hear,
    step,
)
from hypothesis import given
from hypothesis import strategies as st

MARC: Final = Speaker(id="phone", name="Marc")
SPEAKERS: Final = st.sampled_from([MARC, Speaker(id="stranger", name="Stranger")])
TRACKS: Final = st.builds(Track, id=st.just("TR_1"), speaker=SPEAKERS, audio=st.booleans(), encrypted=st.booleans())
ONLY_A_KEY_PROVES: Final = st.one_of(
    st.just(Connected()),
    st.just(Interrupted()),
    st.builds(Lost, reason=st.text()),
    *(st.builds(kind, speaker=SPEAKERS) for kind in (Entered, Gone, Unsubscribed, Muted, Talking)),
    *(st.builds(kind, track=TRACKS) for kind in (Published, Subscribed)),
    st.builds(Undecryptable, speaker=SPEAKERS, reason=st.text()),
)
EVENTS: Final = st.one_of(ONLY_A_KEY_PROVES, st.builds(Decrypted, speaker=SPEAKERS))


def followed(events: list[Event]) -> Call:
    return reduce(lambda call, event: step(call, event)[0], events, NOT_YET_CALLED)


def commanded(events: list[Event]) -> list[Command]:
    return [command for length, event in enumerate(events) for command in step(followed(events[:length]), event)[1]]


def verdicts(events: list[Event]) -> list[type[Command]]:
    return [type(command) for command in commanded(events) if isinstance(command, SayReady | SayFailed)]


def taken(events: list[Event]) -> list[Track]:
    return [command.track for command in commanded(events) if isinstance(command, Subscribe | Listen)]


@given(events=st.lists(ONLY_A_KEY_PROVES))
def test_nobody_is_ever_heard_whose_sound_the_key_did_not_decrypt(events: list[Event]) -> None:
    assert not may_hear(followed(events), MARC)


@given(events=st.lists(EVENTS))
def test_no_track_in_clear_is_ever_taken(events: list[Event]) -> None:
    assert all(track.encrypted for track in taken(events))


@given(events=st.lists(EVENTS))
def test_ready_and_failed_are_said_in_turn(events: list[Event]) -> None:
    assert all(before is not following for before, following in pairwise(verdicts(events)))
