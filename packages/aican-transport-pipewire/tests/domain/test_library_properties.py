from aican_transport_pipewire.domain.library import is_pipewire
from hypothesis import given
from hypothesis import strategies as st


@given(st.text(), st.text())
def test_pipewire_is_found_wherever_the_version_names_it(before: str, after: str) -> None:
    assert is_pipewire(before + "PipeWire" + after)
