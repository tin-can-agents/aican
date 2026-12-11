from typing import Final

from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.domain.phones import NotPaired, Revoked, revoked
from hypothesis import given
from hypothesis import strategies as st

IDS: Final = st.sampled_from(["1", "2", "3", "4"])
PHONES: Final = st.lists(
    st.builds(Phone, id=IDS, name=st.text(), public_key=st.binary(), suites=st.just(frozenset({1}))),
    unique_by=lambda phone: phone.id,
).map(tuple)


def kept(outcome: Revoked | NotPaired) -> tuple[Phone, ...]:
    match outcome:
        case Revoked(kept=kept):
            return kept
        case NotPaired():
            return ()


@given(phones=PHONES, ids=st.lists(IDS).map(tuple))
def test_a_phone_revoked_is_never_kept(phones: tuple[Phone, ...], ids: tuple[str, ...]) -> None:
    assert {phone.id for phone in kept(revoked(phones, ids))}.isdisjoint(ids)
