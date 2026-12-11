from typing import Final

from aican_transport_livekit.domain.envelope import Join, Phone, Sealing, info, statement
from aican_transport_livekit.domain.suite import SUITES
from hypothesis import given
from hypothesis import strategies as st

IDENTIFIERS: Final = st.text(alphabet="0123456789abcdef", min_size=1, max_size=3)
PHONES: Final = st.builds(
    Phone, id=IDENTIFIERS, name=st.text(), public_key=st.binary(), suites=st.just(frozenset(SUITES))
)
JOINS: Final = st.builds(Join, call=IDENTIFIERS, room=st.text(min_size=1), at=st.just(1000))
VERSIONS: Final = st.integers(min_value=1, max_value=3)
SEALINGS: Final = st.builds(Sealing, version=VERSIONS, suite=st.just(SUITES[1]), phone=PHONES, join=JOINS)


def bound(each: Sealing) -> tuple[int, str, str, str]:
    return each.version, each.phone.id, each.join.call, each.join.room


@given(first=SEALINGS, second=SEALINGS)
def test_two_envelopes_are_bound_alike_only_for_one_suite_phone_call_and_room(first: Sealing, second: Sealing) -> None:
    assert (info(first) == info(second)) == (bound(first) == bound(second))


@given(first=SEALINGS, second=SEALINGS)
def test_two_statements_are_alike_only_for_one_suite_phone_call_and_room(first: Sealing, second: Sealing) -> None:
    assert (statement(first, "sealed") == statement(second, "sealed")) == (bound(first) == bound(second))
