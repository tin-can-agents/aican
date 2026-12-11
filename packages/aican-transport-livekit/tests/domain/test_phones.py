from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.domain.phones import NotPaired, Revoked, revoked

ONE = Phone(id="1", name="One", public_key=b"one", suites=frozenset({1}))
TWO = Phone(id="2", name="Two", public_key=b"two", suites=frozenset({1}))


def test_a_phone_revoked_is_no_longer_paired() -> None:
    assert revoked((ONE, TWO), ("1",)) == Revoked(kept=(TWO,), gone=(ONE,))


def test_several_phones_are_revoked_at_once() -> None:
    assert revoked((ONE, TWO), ("2", "1")) == Revoked(kept=(), gone=(ONE, TWO))


def test_nothing_is_revoked_when_one_of_the_phones_is_not_paired() -> None:
    assert revoked((ONE,), ("1", "3")) == NotPaired(ids=("3",))
