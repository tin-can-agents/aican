from aican_transport_mumble.domain.speakers import identified
from hypothesis import given
from hypothesis import strategies as st


@given(st.none() | st.text(), st.integers(min_value=0), st.text())
def test_every_speaker_can_be_told_from_the_others(certificate: str | None, session: int, name: str) -> None:
    assert identified(certificate, session, name).id in {certificate, f"session {session}"} - {""}
