from hypothesis import given
from hypothesis import strategies as st

from aican.features.understanding.domain.meaning import (
    Meaning,
    Route,
    TooFewWords,
    TooUnsure,
    certain,
    meaning_of,
    words_in,
)

UNIT = st.floats(min_value=-1.0, max_value=1.0)
SCORED_ROUTES = st.lists(st.tuples(UNIT, UNIT, st.booleans()), max_size=8)


def routes_of(scored: list[tuple[float, float, bool]]) -> tuple[Route, ...]:
    return tuple(
        Route(name=str(index), threshold=threshold, least_words=0, least_confidence=None, stops=stops, answers=False)
        for index, (_, threshold, stops) in enumerate(scored)
    )


def scores_of(scored: list[tuple[float, float, bool]]) -> tuple[float, ...]:
    return tuple(score for score, _, _ in scored)


def passing(scored: list[tuple[float, float, bool]]) -> list[float]:
    return [score for score, threshold, _ in scored if score >= threshold]


@given(SCORED_ROUTES)
def test_a_chosen_route_always_reaches_its_threshold(scored: list[tuple[float, float, bool]]) -> None:
    meaning = meaning_of(scores_of(scored), routes_of(scored))
    assert meaning.route is None or scored[meaning.route][0] >= scored[meaning.route][1]


@given(SCORED_ROUTES)
def test_the_chosen_score_is_the_best_that_passes(scored: list[tuple[float, float, bool]]) -> None:
    meaning = meaning_of(scores_of(scored), routes_of(scored))
    assert meaning.route is None or meaning.score == max(passing(scored))


def held_by_a_stop(scored: list[tuple[float, float, bool]]) -> bool:
    score, threshold, stops = max(scored, key=lambda each: each[0])
    return stops and score < threshold


@given(SCORED_ROUTES)
def test_no_route_is_chosen_only_when_none_passes_or_a_stop_holds_the_words(
    scored: list[tuple[float, float, bool]],
) -> None:
    held = not passing(scored) or held_by_a_stop(scored)
    assert (meaning_of(scores_of(scored), routes_of(scored)).route is None) == held


@given(SCORED_ROUTES)
def test_only_a_stopping_route_stops(scored: list[tuple[float, float, bool]]) -> None:
    meaning = meaning_of(scores_of(scored), routes_of(scored))
    assert not meaning.stops or scored[meaning.route or 0][2]


LEAST = st.integers(min_value=0, max_value=6)
CONFIDENCE = st.floats(min_value=-3.0, max_value=0.0)
FLOOR = st.none() | CONFIDENCE
HEARD_CONFIDENCE = st.none() | CONFIDENCE
ASKING_ROUTES = st.lists(st.tuples(UNIT, UNIT, LEAST, FLOOR), min_size=1, max_size=8)
TEXT = st.text(alphabet=st.sampled_from(("a", "1", " ", ".", "é", "\t", "-")), max_size=30)

type Asking = list[tuple[float, float, int, float | None]]
type Checked = Meaning | TooFewWords | TooUnsure


def asking_routes_of(scored: Asking) -> tuple[Route, ...]:
    return tuple(
        Route(
            name=str(index), threshold=threshold, least_words=least, least_confidence=floor, stops=False, answers=False
        )
        for index, (_, threshold, least, floor) in enumerate(scored)
    )


def certain_of(scored: Asking, text: str, confidence: float | None) -> tuple[Meaning, Checked]:
    routes = asking_routes_of(scored)
    meaning = meaning_of(tuple(score for score, _, _, _ in scored), routes)
    return meaning, certain(meaning, routes, text, confidence)


def kept_meaning(checked: Checked) -> Meaning:
    match checked:
        case TooFewWords(meaning=meaning) | TooUnsure(meaning=meaning):
            return meaning
        case meaning:
            return meaning


def sure_enough(confidence: float | None, floor: float | None) -> bool:
    return floor is None or confidence is None or confidence >= floor


@given(ASKING_ROUTES, TEXT, HEARD_CONFIDENCE)
def test_a_kept_route_holds_at_least_the_words_it_asks(scored: Asking, text: str, confidence: float | None) -> None:
    kept = kept_meaning(certain_of(scored, text, confidence)[1])
    assert kept.route is None or words_in(text) >= scored[kept.route][2]


@given(ASKING_ROUTES, TEXT, HEARD_CONFIDENCE)
def test_a_kept_route_holds_at_least_the_confidence_it_asks(
    scored: Asking, text: str, confidence: float | None
) -> None:
    kept = kept_meaning(certain_of(scored, text, confidence)[1])
    assert kept.route is None or sure_enough(confidence, scored[kept.route][3])


@given(ASKING_ROUTES, TEXT, HEARD_CONFIDENCE)
def test_a_demotion_leaves_no_route(scored: Asking, text: str, confidence: float | None) -> None:
    checked = certain_of(scored, text, confidence)[1]
    assert not isinstance(checked, TooFewWords | TooUnsure) or checked.meaning.route is None


@given(ASKING_ROUTES, TEXT, HEARD_CONFIDENCE)
def test_certainty_keeps_the_score_and_the_ranking(scored: Asking, text: str, confidence: float | None) -> None:
    meaning, checked = certain_of(scored, text, confidence)
    kept = kept_meaning(checked)
    assert (kept.score, kept.ranking) == (meaning.score, meaning.ranking)


@given(ASKING_ROUTES, TEXT, HEARD_CONFIDENCE)
def test_certainty_never_chooses_another_route(scored: Asking, text: str, confidence: float | None) -> None:
    meaning, checked = certain_of(scored, text, confidence)
    assert kept_meaning(checked).route in {None, meaning.route}


@given(ASKING_ROUTES, TEXT)
def test_an_unknown_confidence_never_demotes(scored: Asking, text: str) -> None:
    assert not isinstance(certain_of(scored, text, None)[1], TooUnsure)


@given(TEXT)
def test_words_never_outnumber_the_runs_between_spaces(text: str) -> None:
    assert 0 <= words_in(text) <= len(text.split())
