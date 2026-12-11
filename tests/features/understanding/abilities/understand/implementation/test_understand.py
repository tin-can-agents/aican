from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest

from aican.features.understanding.abilities.understand.domain.ports import Scores
from aican.features.understanding.abilities.understand.implementation.understand import (
    HEARD_KEPT,
    Understanding,
    follow,
)
from aican.features.understanding.domain.meaning import Meaning, Route

ROUTES = (
    Route(name="stop", threshold=0.75, least_words=0, least_confidence=None, stops=True, answers=False),
    Route(name="yes", threshold=0.5, least_words=0, least_confidence=None, stops=False, answers=False),
)
STOP = Meaning(route=0, score=0.9, stops=True, answers=False, ranking=(("stop", 0.9), ("yes", 0.2)))
YES = Meaning(route=1, score=0.8, stops=False, answers=False, ranking=(("yes", 0.8), ("stop", 0.1)))
ALLOWED = frozenset({"mcp__voice__reply"})


@dataclass
class KeywordScores:
    asked: list[str] = field(default_factory=list)

    def __call__(self, text: str) -> Sequence[float]:
        self.asked.append(text)
        return (0.9, 0.2) if "stop" in text.lower() else (0.1, 0.8)


def always_written() -> bool:
    return True


def understanding(scores: Scores) -> Understanding:
    return Understanding(scores=scores, routes=ROUTES, written=always_written)


def test_words_are_understood_from_their_scores() -> None:
    assert understanding(KeywordScores())("Stop.") == STOP


def test_words_are_scored_without_their_surrounding_spaces() -> None:
    scores = KeywordScores()
    _ = understanding(scores)("  Yes.  ")
    assert scores.asked == ["Yes."]


def test_the_same_words_are_scored_once() -> None:
    scores = KeywordScores()
    understood = understanding(scores)
    _ = understood("Yes.")
    _ = understood("Yes.")
    assert scores.asked == ["Yes."]


def test_new_words_are_scored_again() -> None:
    understood = understanding(KeywordScores())
    _ = understood("Stop.")
    assert understood("Yes.") == YES


def test_words_close_to_no_route_are_understood_as_nothing() -> None:
    understood = Understanding(
        scores=KeywordScores(),
        routes=(
            Route(name="stop", threshold=0.95, least_words=0, least_confidence=None, stops=True, answers=False),
            ROUTES[1],
        ),
        written=always_written,
    )
    assert understood("Stop.").route is None


WORDY_STOP = (
    Route(name="stop", threshold=0.75, least_words=2, least_confidence=None, stops=True, answers=False),
    ROUTES[1],
)


def test_words_too_few_for_their_route_are_understood_as_nothing() -> None:
    assert Understanding(scores=KeywordScores(), routes=WORDY_STOP, written=always_written)("Stop.").route is None


def test_words_enough_for_their_route_take_it() -> None:
    assert Understanding(scores=KeywordScores(), routes=WORDY_STOP, written=always_written)("Stop now.") == STOP


def test_words_too_few_for_their_route_are_logged_with_why(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = Understanding(scores=KeywordScores(), routes=WORDY_STOP, written=always_written)("Stop.")
    assert "understood 'Stop.' as nothing (0.90): stop asks at least 2 words, it holds 1" in caplog.text


SURE_STOP = (
    Route(name="stop", threshold=0.75, least_words=0, least_confidence=-0.8, stops=True, answers=False),
    ROUTES[1],
)


def sure(scores: Scores) -> Understanding:
    return Understanding(scores=scores, routes=SURE_STOP, written=always_written)


def test_words_heard_with_too_little_confidence_for_their_route_are_understood_as_nothing() -> None:
    assert sure(KeywordScores()).heard("Stop now.", -1.03).route is None


def test_words_heard_with_enough_confidence_take_their_route() -> None:
    assert sure(KeywordScores()).heard("Stop now.", -0.5) == STOP


def test_words_heard_without_a_confidence_take_their_route() -> None:
    assert sure(KeywordScores()).heard("Stop now.", None) == STOP


def test_words_never_heard_are_understood_without_a_confidence() -> None:
    assert sure(KeywordScores())("Stop now.") == STOP


def test_words_heard_unsure_stay_of_no_route_when_understood_again() -> None:
    understood = sure(KeywordScores())
    _ = understood.heard("Stop now.", -1.03)
    _ = understood("Yes.")
    assert understood("  Stop now. ").route is None


def test_words_heard_again_with_more_confidence_take_their_route() -> None:
    understood = sure(KeywordScores())
    _ = understood.heard("Stop now.", -1.03)
    assert understood.heard("Stop now.", -0.5) == STOP


def heard_since(understood: Understanding, sentences: int) -> Understanding:
    for index in range(sentences):
        _ = understood.heard(f"Yes {index}.", -0.5)
    return understood


def test_the_confidence_of_words_heard_long_ago_is_forgotten() -> None:
    understood = sure(KeywordScores())
    _ = understood.heard("Stop now.", -1.03)
    assert heard_since(understood, HEARD_KEPT)("Stop now.") == STOP


def test_the_confidence_of_words_heard_lately_is_kept() -> None:
    understood = sure(KeywordScores())
    _ = understood.heard("Stop now.", -1.03)
    assert heard_since(understood, HEARD_KEPT - 1)("Stop now.").route is None


def test_the_confidence_of_words_heard_outlives_new_routes() -> None:
    understood = understanding(KeywordScores())
    _ = understood.heard("Stop now.", -1.03)
    understood.reroute(SURE_STOP)
    assert understood("Stop now.").route is None


def test_words_heard_with_too_little_confidence_are_logged_with_why(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = sure(KeywordScores()).heard("Stop now.", -1.03)
    assert "understood 'Stop now.' as nothing (0.90): stop asks a confidence of at least -0.80, it holds -1.03" in (
        caplog.text
    )


def never_written() -> bool:
    return False


def test_words_understood_while_nothing_is_written_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = Understanding(scores=KeywordScores(), routes=WORDY_STOP, written=never_written)("Stop.")
    assert caplog.messages == []


HIGHER_STOP = (
    Route(name="stop", threshold=0.95, least_words=0, least_confidence=None, stops=True, answers=False),
    ROUTES[1],
)


def rerouted_after(words: str) -> Understanding:
    understood = understanding(KeywordScores())
    _ = understood(words)
    understood.reroute(HIGHER_STOP)
    return understood


def test_rerouted_words_are_understood_with_the_new_thresholds() -> None:
    assert rerouted_after("Stop.")("Stop.").route is None


def test_the_routes_are_replaced_by_the_new_ones() -> None:
    assert rerouted_after("Stop.").routes == HIGHER_STOP


@dataclass
class WatchedFlag:
    up: bool = False
    hoisted: int = 0

    def hoist(self) -> None:
        self.hoisted += 1
        self.up = True

    def lower(self) -> bool:
        was_up, self.up = self.up, False
        return was_up


def followed(*meanings: Meaning) -> WatchedFlag:
    flag = WatchedFlag()
    for meaning in meanings:
        follow(flag, meaning)
    return flag


def test_a_stop_raises_the_flag() -> None:
    assert followed(STOP).up


def test_a_stop_after_a_stop_keeps_the_flag() -> None:
    assert followed(STOP, STOP).up


def test_the_next_message_lowers_the_flag() -> None:
    assert not followed(STOP, YES).up


def test_a_message_without_a_flag_leaves_none() -> None:
    assert followed(YES).hoisted == 0


def test_a_stop_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = followed(STOP)
    assert "stop asked: tools refused until the next message" in caplog.text


def test_a_stop_lifted_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = followed(STOP, YES)
    assert "stop lifted by a new message" in caplog.text


def test_a_message_with_no_stop_to_lift_logs_no_lift(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = followed(YES)
    assert "stop lifted" not in caplog.text
