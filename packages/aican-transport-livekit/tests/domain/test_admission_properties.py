from aican_transport_livekit.domain.admission import Admission, claims
from hypothesis import given
from hypothesis import strategies as st

MOMENTS = st.integers(min_value=0)


@given(now=MOMENTS, lifetime=st.integers(min_value=1), room=st.text())
def test_a_token_ends_after_its_lifetime(now: int, lifetime: int, room: str) -> None:
    admission = Admission(room=room, identity="aican", issuer="key", lifetime=lifetime)
    assert claims(admission, now)["exp"] == now + lifetime
