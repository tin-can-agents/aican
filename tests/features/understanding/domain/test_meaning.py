import pytest

from aican.features.understanding.domain.meaning import (
    RANKED,
    Meaning,
    Route,
    TooFewWords,
    TooUnsure,
    certain,
    meaning_of,
    words_in,
)

ROUTES = (
    Route(name="stop", threshold=0.75, least_words=0, least_confidence=None, stops=True, answers=False),
    Route(name="yes", threshold=0.5, least_words=0, least_confidence=None, stops=False, answers=False),
    Route(name="question", threshold=0.5, least_words=0, least_confidence=None, stops=False, answers=False),
)
ANSWERED_ROUTES = (
    Route(name="yes", threshold=0.5, least_words=0, least_confidence=None, stops=False, answers=False),
    Route(name="presence", threshold=0.5, least_words=0, least_confidence=None, answers=True, stops=False),
)
STRICT_ROUTES = (
    *ROUTES[:2],
    Route(name="question", threshold=0.75, least_words=0, least_confidence=None, stops=False, answers=False),
)
MANY_ROUTES = (
    *ROUTES,
    Route(name="thanks", threshold=0.5, least_words=0, least_confidence=None, stops=False, answers=False),
)


def test_the_closest_route_above_its_threshold_is_chosen() -> None:
    assert meaning_of((0.2, 0.6, 0.9), ROUTES) == Meaning(
        route=2, score=0.9, stops=False, answers=False, ranking=(("question", 0.9), ("yes", 0.6), ("stop", 0.2))
    )


def test_a_route_asking_to_stop_carries_the_stop() -> None:
    assert meaning_of((0.8, 0.6, 0.3), ROUTES).stops


def test_a_route_its_acknowledgement_answers_carries_the_answer() -> None:
    assert meaning_of((0.2, 0.9), ANSWERED_ROUTES).answers


def test_a_route_its_acknowledgement_does_not_answer_carries_no_answer() -> None:
    assert not meaning_of((0.9, 0.2), ANSWERED_ROUTES).answers


def test_a_score_equal_to_the_threshold_passes() -> None:
    assert meaning_of((0.75, 0.1, 0.1), ROUTES).route == 0


def test_a_closer_route_below_its_own_threshold_gives_way_to_the_next() -> None:
    assert meaning_of((0.2, 0.6, 0.7), STRICT_ROUTES) == Meaning(
        route=1, score=0.6, stops=False, answers=False, ranking=(("question", 0.7), ("yes", 0.6), ("stop", 0.2))
    )


def test_words_closest_to_a_stop_below_its_threshold_take_no_route() -> None:
    assert meaning_of((0.7, 0.6, 0.3), ROUTES) == Meaning(
        route=None, score=0.7, stops=False, answers=False, ranking=(("stop", 0.7), ("yes", 0.6), ("question", 0.3))
    )


def test_words_close_to_no_route_have_no_route() -> None:
    assert meaning_of((0.7, 0.4, 0.3), ROUTES) == Meaning(
        route=None, score=0.7, stops=False, answers=False, ranking=(("stop", 0.7), ("yes", 0.4), ("question", 0.3))
    )


def test_no_route_means_no_route_and_no_stop() -> None:
    assert meaning_of((), ()) == Meaning(route=None, score=0.0, stops=False, answers=False, ranking=())


def test_only_the_closest_routes_are_ranked() -> None:
    assert len(meaning_of((0.1, 0.2, 0.3, 0.4), MANY_ROUTES).ranking) == RANKED


def test_the_ranking_leaves_out_the_farthest_route() -> None:
    assert [name for name, _ in meaning_of((0.1, 0.2, 0.3, 0.4), MANY_ROUTES).ranking] == ["thanks", "question", "yes"]


def test_routes_as_close_keep_their_order_in_the_ranking() -> None:
    assert [name for name, _ in meaning_of((0.5, 0.5, 0.5), ROUTES).ranking] == ["stop", "yes", "question"]


def test_scores_that_do_not_match_the_routes_are_refused() -> None:
    with pytest.raises(ValueError, match="zip"):
        _ = meaning_of([0.9], ROUTES)


END_ROUTES = (
    Route(name="yes", threshold=0.5, least_words=0, least_confidence=None, stops=False, answers=False),
    Route(name="end", threshold=0.78, least_words=2, least_confidence=-0.8, stops=False, answers=False),
)
END = Meaning(route=1, score=0.88, stops=False, answers=False, ranking=(("end", 0.88), ("yes", 0.1)))
NOTHING = Meaning(route=None, score=0.4, stops=False, answers=False, ranking=(("end", 0.4), ("yes", 0.1)))


def test_a_word_is_a_run_between_spaces_that_holds_a_letter_or_a_digit() -> None:
    assert words_in(" Bye , see  you 2 - ") == 4


def test_a_route_reached_with_enough_words_is_kept() -> None:
    assert certain(END, END_ROUTES, "Au revoir.", -0.5) == END


def test_a_route_reached_with_fewer_words_than_it_asks_is_demoted() -> None:
    assert certain(END, END_ROUTES, "Bye.", -0.5) == TooFewWords(
        route="end",
        words=1,
        least=2,
        meaning=Meaning(route=None, score=0.88, stops=False, answers=False, ranking=(("end", 0.88), ("yes", 0.1))),
    )


def test_a_demoted_route_neither_stops_nor_answers() -> None:
    stopping = Meaning(route=1, score=0.9, stops=True, answers=True, ranking=(("end", 0.9),))
    assert certain(stopping, END_ROUTES, "Bye.", -0.5) == TooFewWords(
        route="end",
        words=1,
        least=2,
        meaning=Meaning(route=None, score=0.9, stops=False, answers=False, ranking=(("end", 0.9),)),
    )


def test_words_of_no_route_stay_of_no_route() -> None:
    assert certain(NOTHING, END_ROUTES, "Bye.", -2.0) == NOTHING


def test_a_route_reached_with_a_confidence_below_the_one_it_asks_is_demoted() -> None:
    assert certain(END, END_ROUTES, "Au revoir.", -1.03) == TooUnsure(
        route="end",
        confidence=-1.03,
        least=-0.8,
        meaning=Meaning(route=None, score=0.88, stops=False, answers=False, ranking=(("end", 0.88), ("yes", 0.1))),
    )


def test_a_route_reached_with_the_very_confidence_it_asks_is_kept() -> None:
    assert certain(END, END_ROUTES, "Au revoir.", -0.8) == END


def test_a_route_reached_without_a_confidence_to_weigh_is_kept() -> None:
    assert certain(END, END_ROUTES, "Au revoir.", None) == END


def test_a_route_that_asks_no_confidence_keeps_any() -> None:
    yes = Meaning(route=0, score=0.9, stops=False, answers=False, ranking=(("yes", 0.9),))
    assert certain(yes, END_ROUTES, "Oui.", -5.0) == yes


def test_too_few_words_are_told_before_too_little_confidence() -> None:
    assert isinstance(certain(END, END_ROUTES, "Bye.", -1.03), TooFewWords)
