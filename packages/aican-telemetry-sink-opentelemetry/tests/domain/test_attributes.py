from aican_telemetry_sink.reports import (
    Acknowledged,
    AcknowledgementChosen,
    FinishedTurn,
    Forwarded,
    Understood,
    Unsaid,
)
from aican_telemetry_sink_opentelemetry.domain.attributes import (
    chosen_attributes,
    forwarded_attributes,
    played_attributes,
    turn_attributes,
    unsaid_attributes,
)


def turn(*, interrupted: bool, response: float | None) -> FinishedTurn:
    return FinishedTurn(start=1.0, end=4.0, steps=(), interrupted=interrupted, response=response)


def forwarded(route: str | None, fallback: str | None) -> Forwarded:
    return Forwarded(
        text="Where are we?",
        interrupted=True,
        understood=Understood(route=route, ranking=(("question", 0.8), ("idea", 0.3)), fallback=fallback),
        voice_end=1.5,
        at=2.0,
    )


def chosen(
    sentence: str | None, reason: str | None, phrasing: float | None, voicing: float | None
) -> dict[str, object]:
    return dict(
        chosen_attributes(
            AcknowledgementChosen(
                words="Where are we?",
                sentence=sentence,
                source="phrased",
                reason=reason,
                phrasing=phrasing,
                voicing=voicing,
                waited=0.2,
                at=2.4,
            )
        )
    )


UNDERSTOOD = {
    "aican.utterance.text": "Where are we?",
    "aican.utterance.interrupted": True,
    "aican.voice.end_time_unix_nano": 7,
    "aican.route.ranking": ({"route": "question", "score": 0.8}, {"route": "idea", "score": 0.3}),
}
CHOSEN = {
    "aican.utterance.text": "Where are we?",
    "aican.acknowledgement.source": "phrased",
    "aican.acknowledgement.wait.duration": 0.2,
}


def test_a_turn_tells_whether_it_was_interrupted() -> None:
    assert turn_attributes(turn(interrupted=True, response=None)) == {"interrupted": True}


def test_a_turn_answered_tells_its_response() -> None:
    assert turn_attributes(turn(interrupted=False, response=2.5)) == {"interrupted": False, "response.latency": 2.5}


def test_an_utterance_tells_what_was_said_and_its_ranking() -> None:
    assert forwarded_attributes(forwarded(None, None), 7) == UNDERSTOOD


def test_an_utterance_tells_its_route() -> None:
    assert forwarded_attributes(forwarded("question", None), 7) == {**UNDERSTOOD, "aican.route.name": "question"}


def test_an_utterance_tells_what_it_fell_back_on() -> None:
    assert forwarded_attributes(forwarded(None, "neutral"), 7) == {**UNDERSTOOD, "aican.route.fallback": "neutral"}


def test_an_acknowledgement_played_tells_its_sentence_and_the_words_it_answers() -> None:
    assert played_attributes(Acknowledged(sentence="Let me see.", words="Where are we?", at=2.5)) == {
        "aican.acknowledgement.sentence": "Let me see.",
        "aican.utterance.text": "Where are we?",
    }


def test_an_acknowledgement_chosen_leaves_out_what_never_happened() -> None:
    assert chosen(None, None, None, None) == CHOSEN


def test_an_acknowledgement_chosen_tells_all_that_happened() -> None:
    assert chosen("I am listening.", "late", 0.6, 0.3) == {
        **CHOSEN,
        "aican.acknowledgement.sentence": "I am listening.",
        "aican.acknowledgement.reason": "late",
        "aican.acknowledgement.phrasing.duration": 0.6,
        "aican.acknowledgement.voicing.duration": 0.3,
    }


def test_a_reminder_of_text_left_unsaid_carries_the_whole_text_written() -> None:
    report = Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list.", at=2.0)
    assert unsaid_attributes(report)["aican.reminder.text"] == "A long list."
