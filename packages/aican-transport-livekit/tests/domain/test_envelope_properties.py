from typing import Final

from aican_transport_livekit.domain.envelope import LeftOut, Phone, Sealing, sealing
from aican_transport_livekit.domain.suite import SUITES
from hypothesis import given
from hypothesis import strategies as st

IDENTIFIERS: Final = st.text(alphabet="0123456789abcdef", min_size=1)
PHONES: Final = st.builds(
    Phone, id=IDENTIFIERS, name=st.text(), public_key=st.binary(), suites=st.just(frozenset(SUITES))
)
ROOMS: Final = st.text(min_size=1)


def info_of(phone: Phone, room: str) -> bytes | None:
    match sealing(SUITES, phone, room):
        case Sealing(info=info):
            return info
        case LeftOut():
            return None


@given(first=PHONES, second=PHONES, here=ROOMS, there=ROOMS)
def test_two_envelopes_are_bound_alike_only_for_one_phone_in_one_room(
    first: Phone, second: Phone, here: str, there: str
) -> None:
    assert (info_of(first, here) == info_of(second, there)) == ((first.id, here) == (second.id, there))
