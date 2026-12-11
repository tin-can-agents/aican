from aican_transport.received import Speaker
from aican_transport_mumble.domain.speakers import identified, removal


def test_a_speaker_is_known_by_their_certificate() -> None:
    assert identified("6f0b", 1, "marc") == Speaker(id="6f0b", name="marc")


def test_a_speaker_without_certificate_is_known_by_their_session() -> None:
    assert identified(None, 4, "guest") == Speaker(id="session 4", name="guest")


def test_a_speaker_whose_certificate_is_empty_is_known_by_their_session() -> None:
    assert identified("", 4, "guest") == Speaker(id="session 4", name="guest")


def test_a_speaker_who_left_by_themselves_was_not_removed() -> None:
    assert removal(None, "spam", banned=True) == ""


def test_a_ban_tells_who_and_why() -> None:
    assert removal(3, "spam", banned=True) == ", banned by session 3: 'spam'"


def test_a_kick_tells_who_and_why() -> None:
    assert removal(3, "", banned=False) == ", kicked by session 3: ''"
