from aican_acknowledgement_router.candidates import candidates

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
