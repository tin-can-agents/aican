from aican_acknowledgement.ports import Request
from aican_acknowledgement_router.domain.candidates import candidates, kind_of

POOLS = {"question": ("Let me see.", "Good question."), "empty": ()}


def test_there_is_no_candidate_before_any_pool_is_recorded() -> None:
    assert candidates({}, "question", None) == ()


def test_the_kind_of_the_words_chooses_the_pool() -> None:
    assert candidates(POOLS, "question", None) == ("Let me see.", "Good question.")


def test_an_empty_pool_has_no_candidate() -> None:
    assert candidates(POOLS, "empty", None) == ()


def test_the_last_sentence_played_is_not_a_candidate() -> None:
    assert candidates(POOLS, "question", "Let me see.") == ("Good question.",)


def test_the_only_sentence_of_a_pool_is_said_again() -> None:
    assert candidates({"neutral": ("Fine.",)}, "neutral", "Fine.") == ("Fine.",)


def asked(route: str | None) -> Request:
    return Request(words="Where are we?", route=route, fallback="neutral", voice="first")


def test_the_route_of_the_words_is_their_kind() -> None:
    assert kind_of(asked("question")) == "question"


def test_words_of_no_route_are_of_the_kind_they_fall_back_on() -> None:
    assert kind_of(asked(None)) == "neutral"
