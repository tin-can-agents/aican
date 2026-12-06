from aican_acknowledgement.ports import Refused, Request


def test_a_request_tells_the_words_their_route_and_the_voice_to_say_them_in() -> None:
    request = Request(words="Hi?", route=None, fallback="neutral_question", voice="first")
    assert (request.words, request.route, request.fallback, request.voice) == (
        "Hi?",
        None,
        "neutral_question",
        "first",
    )


def test_a_refused_phrase_says_why() -> None:
    assert Refused(reason="empty", phrase="", matched=None).reason == "empty"
