import logging
from dataclasses import dataclass
from typing import Final

import pytest

from aican.features.control.abilities.recognize_orders.domain.direct_orders import Intent
from aican.features.conversation.domain.turn_taking import (
    Event,
    Ordering,
    PauseAsked,
    ResumeAsked,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    Transcribed,
    VoiceDetected,
)
from aican.features.hearing.abilities.listen.domain.heard import Heard, Speaking, TurnChecked, Utterance, VoiceStarted
from aican.features.hearing.abilities.transcribe.domain.rescue import (
    Begun,
    Dropped,
    Ended,
    Keeping,
    Rescue,
    Said,
    Unheard,
)
from aican.features.hearing.domain.utterance import Dismissed
from tests.entrypoints.conftest import Wire, taken

pytestmark = pytest.mark.anyio

DISMISSED = Dismissed(voice=0.1, duration=0.3, pcm=b"\x01\x00", ended=2.0)
EARLY = TurnChecked(probability=0.9, pause=0.2, finished=True)


@dataclass(frozen=True, slots=True)
class FixedGrammar:
    intent: Intent | None
    sentences: tuple[str, ...] = ()

    def __call__(self, _text: str, /) -> Intent | None:
        return self.intent


louder: Final = FixedGrammar(Intent(name="speak_louder", tool=None, channel="voice", slots=()))
unheard: Final = FixedGrammar(None)
resuming: Final = FixedGrammar(Intent(name="resume", tool=None, channel=None, slots=()))


async def heard(wire: Wire, each: Heard) -> tuple[list[Event], list[bytes | Dismissed]]:
    async with wire() as wired:
        await wired.heard.heard(each)
        return taken(wired.events), taken(wired.utterances)


async def test_a_voice_that_starts_is_told_to_the_conversation(wire: Wire) -> None:
    assert await heard(wire, VoiceStarted(at=1.0)) == ([SpeechStarted(at=1.0)], [])


async def test_a_voice_that_goes_on_is_told_to_the_conversation(wire: Wire) -> None:
    assert await heard(wire, Speaking(at=1.0)) == ([VoiceDetected(at=1.0)], [])


async def test_an_utterance_ends_the_speech_and_goes_to_the_transcription(wire: Wire) -> None:
    utterance = Utterance(pcm=b"\x01\x00", ended=2.0, turn_probability=0.8)
    assert await heard(wire, utterance) == ([SpeechEnded(at=2.0, turn_probability=0.8)], [b"\x01\x00"])


async def test_a_dismissed_sound_goes_to_the_transcription_alone(wire: Wire) -> None:
    assert await heard(wire, DISMISSED) == ([], [DISMISSED])


@pytest.mark.parametrize(
    ("finished", "told"),
    [
        (EARLY, "turn finished (p=0.90) after 0.20 s of silence, 0.80 s sooner than the silence rule"),
        (
            TurnChecked(probability=0.1, pause=0.2, finished=False),
            "turn not finished (p=0.10) after 0.20 s of silence",
        ),
    ],
)
async def test_the_end_of_turn_judged_is_logged(
    wire: Wire, caplog: pytest.LogCaptureFixture, finished: TurnChecked, told: str
) -> None:
    async with wire(end_of_turn={"silence": 1.0}) as wired:
        with caplog.at_level(logging.INFO):
            await wired.heard.heard(finished)
    assert told in caplog.messages


@pytest.mark.parametrize(
    ("text", "keeping"), [("stop", Keeping.STOP), ("question", None), ("thanks for watching", None)]
)
async def test_a_text_is_kept_when_its_meaning_stops(wire: Wire, text: str, keeping: Keeping | None) -> None:
    async with wire() as wired:
        assert wired.heard.keeps(text) is keeping


async def test_an_order_that_means_no_stop_is_not_kept(wire: Wire) -> None:
    async with wire() as wired:
        wired.pipeline.before_the_agent.orders.grammar = louder
        assert wired.heard.keeps("speak louder") is None


async def kept_while_a_yes_is_awaited(wire: Wire, text: str, *, awaiting: bool) -> Keeping | None:
    async with wire() as wired:
        wired.tunable.running.awaiting_yes = awaiting
        return wired.heard.keeps(text)


@pytest.mark.parametrize(
    ("text", "awaiting", "keeping"),
    [
        ("Yes.", True, Keeping.YES),
        ("Yes.", False, None),
        ("okay", True, None),
        ("Thanks for watching.", True, None),
        ("stop", True, Keeping.STOP),
    ],
)
async def test_a_yes_is_kept_only_while_it_is_awaited(
    wire: Wire, text: str, keeping: Keeping | None, *, awaiting: bool
) -> None:
    assert await kept_while_a_yes_is_awaited(wire, text, awaiting=awaiting) is keeping


async def told(wire: Wire, rescue: Rescue) -> list[Event]:
    async with wire() as wired:
        await wired.heard.told(rescue)
        return taken(wired.events)


@pytest.mark.parametrize(
    ("rescue", "events"),
    [
        (Begun(at=1.0), [SpeechStarted(at=1.0)]),
        (Ended(at=2.0), [SpeechEnded(at=2.0, turn_probability=None)]),
        (Dropped(voice=0.1, duration=0.3), [SoundDismissed()]),
        (Unheard(duration=0.3), []),
    ],
)
async def test_what_becomes_of_a_dismissed_sound_is_told_to_the_conversation(
    wire: Wire, rescue: Rescue, events: list[Event]
) -> None:
    assert await told(wire, rescue) == events


async def transcribed(wire: Wire, text: str) -> Transcribed:
    async with wire() as wired:
        await wired.heard.transcribed(text, None)
        (event,) = taken(wired.events)
    assert isinstance(event, Transcribed)
    return event


async def route_heard(wire: Wire, confidence: float) -> str | None:
    async with wire(understanding={"end_least_words": 1, "end_least_confidence": -0.8}) as wired:
        await wired.heard.transcribed("end", confidence)
        return wired.pipeline.before_the_agent.route_of("end")


async def test_a_goodbye_heard_with_too_little_confidence_takes_no_route(wire: Wire) -> None:
    assert await route_heard(wire, -1.03) is None


async def test_a_goodbye_heard_with_enough_confidence_takes_the_end_route(wire: Wire) -> None:
    assert await route_heard(wire, -0.5) == "end"


async def test_a_dismissed_sound_that_asks_to_stop_is_taken_as_said(wire: Wire) -> None:
    (event,) = await told(wire, Said(text="stop", keeping=Keeping.STOP))
    assert isinstance(event, Transcribed)
    assert (event.text, event.stops) == ("stop", True)


async def test_a_dismissed_sound_that_says_the_awaited_yes_is_taken_as_a_yes(wire: Wire) -> None:
    (event,) = await told(wire, Said(text="Yes.", keeping=Keeping.YES))
    assert isinstance(event, Transcribed)
    assert event.confirming


@pytest.mark.parametrize(
    ("keeping", "logged"),
    [
        (Keeping.STOP, "kept a dismissed sound, since it asks to stop"),
        (Keeping.YES, "kept a dismissed sound, since it says the awaited yes"),
    ],
)
async def test_why_a_dismissed_sound_is_kept_is_logged(
    wire: Wire, caplog: pytest.LogCaptureFixture, keeping: Keeping, logged: str
) -> None:
    with caplog.at_level(logging.INFO):
        _ = await told(wire, Said(text="Yes.", keeping=keeping))
    assert logged in caplog.messages


async def test_words_are_transcribed_with_what_they_mean(wire: Wire) -> None:
    event = await transcribed(wire, "presence")
    assert (event.text, event.noise, event.stops, event.answered, event.ordered) == (
        "presence",
        False,
        False,
        True,
        None,
    )


async def test_a_hallucination_is_transcribed_as_noise(wire: Wire) -> None:
    event = await transcribed(wire, "Thanks for watching.")
    assert (event.noise, event.stops, event.answered, event.approving) == (True, False, False, False)


async def test_a_word_of_approval_is_transcribed_as_approving(wire: Wire) -> None:
    assert (await transcribed(wire, "okay")).approving


async def test_a_yes_is_transcribed_as_confirming(wire: Wire) -> None:
    assert (await transcribed(wire, "Yes.")).confirming


async def test_a_word_of_approval_that_is_no_yes_does_not_confirm(wire: Wire) -> None:
    assert not (await transcribed(wire, "okay")).confirming


async def test_a_yes_heard_as_a_hallucination_does_not_confirm(wire: Wire) -> None:
    assert not (await transcribed(wire, "Thanks for watching.")).confirming


async def test_an_order_is_transcribed_with_how_it_was_asked(wire: Wire) -> None:
    async with wire() as wired:
        orders = wired.pipeline.before_the_agent.orders
        orders.grammar = louder
        await wired.heard.transcribed("speak louder", None)
        (event,) = taken(wired.events)
    assert isinstance(event, Transcribed)
    assert event.ordered is Ordering.NAMED


async def anticipated(wire: Wire, text: str, *, voice_ready: bool) -> list[str]:
    async with wire() as wired:
        wired.tunable.running.voice_ready = voice_ready
        await wired.heard.transcribed(text, None)
        return [request.words for request in wired.acknowledging.anticipated]


async def test_the_acknowledgement_is_prepared_as_soon_as_the_words_are_known(wire: Wire) -> None:
    assert await anticipated(wire, "question", voice_ready=True) == ["question"]


async def test_no_acknowledgement_is_prepared_before_the_voice_is_ready(wire: Wire) -> None:
    assert await anticipated(wire, "question", voice_ready=False) == []


async def switched(wire: Wire, text: str) -> list[Event]:
    async with wire() as wired:
        await wired.heard.transcribed(text, None)
        return taken(wired.events)


async def test_the_phrase_that_pauses_the_listening_asks_for_it(wire: Wire) -> None:
    assert await switched(wire, "Pause listening.") == [PauseAsked(spoken=True)]


async def test_the_phrase_that_resumes_the_listening_asks_for_it(wire: Wire) -> None:
    (event,) = await switched(wire, "Resume listening.")
    assert isinstance(event, ResumeAsked)
    assert event.spoken


async def test_no_acknowledgement_is_prepared_while_the_listening_is_paused(wire: Wire) -> None:
    async with wire() as wired:
        wired.tunable.running.voice_ready = True
        wired.tunable.running.listening_paused = True
        await wired.heard.transcribed("question", None)
        assert wired.acknowledging.anticipated == []


@pytest.mark.parametrize("text", ["stop", "question", "speak louder", "Thanks for watching."])
async def test_nothing_said_while_the_listening_is_paused_is_logged(
    wire: Wire, caplog: pytest.LogCaptureFixture, text: str
) -> None:
    async with wire() as wired:
        wired.tunable.running.listening_paused = True
        wired.pipeline.before_the_agent.orders.grammar = louder if text == "speak louder" else unheard
        with caplog.at_level(logging.DEBUG):
            await wired.heard.told(Said(text=text, keeping=Keeping.STOP))
            _ = wired.heard.keeps(text)
    assert [message for message in caplog.messages if repr(text) in message] == []


async def test_an_order_to_resume_is_transcribed_as_such(wire: Wire) -> None:
    async with wire() as wired:
        wired.pipeline.before_the_agent.orders.grammar = resuming
        await wired.heard.transcribed("let's resume", None)
        (event,) = taken(wired.events)
    assert isinstance(event, Transcribed)
    assert event.ordered is Ordering.RESUME


async def test_an_order_to_resume_has_its_acknowledgement_prepared_as_words_once_the_voice_is_ready(
    wire: Wire,
) -> None:
    async with wire() as wired:
        wired.tunable.running.voice_ready = True
        wired.pipeline.before_the_agent.orders.grammar = resuming
        await wired.heard.transcribed("let's resume", None)
        prepared = [request.words for request in wired.acknowledging.anticipated]
    assert prepared == ["let's resume"]
