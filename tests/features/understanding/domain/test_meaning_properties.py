from hypothesis import given
from hypothesis import strategies as st

from aican.features.understanding.domain.meaning import Meaning, Route, TooFewWords, certain, meaning_of, words_in

UNIT = st.floats(min_value=-1.0, max_value=1.0)
SCORED_ROUTES = st.lists(st.tuples(UNIT, UNIT, st.booleans()), max_size=8)


def routes_of(scored: list[tuple[float, float, bool]]) -> tuple[Route, ...]:
    return tuple(
        Route(name=str(index), threshold=threshold, least_words=0, stops=stops, answers=False)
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


@given(SCORED_ROUTES)
def test_no_route_is_chosen_only_when_none_passes(scored: list[tuple[float, float, bool]]) -> None:
    assert (meaning_of(scores_of(scored), routes_of(scored)).route is None) == (not passing(scored))


@given(SCORED_ROUTES)
def test_only_a_stopping_route_stops(scored: list[tuple[float, float, bool]]) -> None:
    meaning = meaning_of(scores_of(scored), routes_of(scored))
    assert not meaning.stops or scored[meaning.route or 0][2]


LEAST = st.integers(min_value=0, max_value=6)
ASKING_ROUTES = st.lists(st.tuples(UNIT, UNIT, LEAST), min_size=1, max_size=8)
TEXT = st.text(alphabet=st.sampled_from(("a", "1", " ", ".", "é", "\t", "-")), max_size=30)


def asking_routes_of(scored: list[tuple[float, float, int]]) -> tuple[Route, ...]:
    return tuple(
        Route(name=str(index), threshold=threshold, least_words=least, stops=False, answers=False)
        for index, (_, threshold, least) in enumerate(scored)
    )


def certain_of(scored: list[tuple[float, float, int]], text: str) -> tuple[Meaning, Meaning | TooFewWords]:
    routes = asking_routes_of(scored)
    meaning = meaning_of(tuple(score for score, _, _ in scored), routes)
    return meaning, certain(meaning, routes, text)


def kept_meaning(checked: Meaning | TooFewWords) -> Meaning:
    match checked:
        case TooFewWords(meaning=meaning):
            return meaning
        case meaning:
            return meaning


@given(ASKING_ROUTES, TEXT)
def test_a_kept_route_holds_at_least_the_words_it_asks(scored: list[tuple[float, float, int]], text: str) -> None:
    kept = kept_meaning(certain_of(scored, text)[1])
    assert kept.route is None or words_in(text) >= scored[kept.route][2]


@given(ASKING_ROUTES, TEXT)
def test_a_demotion_leaves_no_route(scored: list[tuple[float, float, int]], text: str) -> None:
    checked = certain_of(scored, text)[1]
    assert not isinstance(checked, TooFewWords) or checked.meaning.route is None


@given(ASKING_ROUTES, TEXT)
def test_certainty_keeps_the_score_and_the_ranking(scored: list[tuple[float, float, int]], text: str) -> None:
    meaning, checked = certain_of(scored, text)
    kept = kept_meaning(checked)
    assert (kept.score, kept.ranking) == (meaning.score, meaning.ranking)


@given(ASKING_ROUTES, TEXT)
def test_certainty_never_chooses_another_route(scored: list[tuple[float, float, int]], text: str) -> None:
    meaning, checked = certain_of(scored, text)
    assert kept_meaning(checked).route in {None, meaning.route}


@given(TEXT)
def test_words_never_outnumber_the_runs_between_spaces(text: str) -> None:
    assert 0 <= words_in(text) <= len(text.split())
