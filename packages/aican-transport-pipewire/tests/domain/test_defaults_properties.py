from aican_transport_pipewire.domain.defaults import announced
from hypothesis import given
from hypothesis import strategies as st

LINES = st.text(alphabet=st.characters(exclude_categories=["Cc", "Zl", "Zp"]))


@given(st.sampled_from(["update", "remove"]), LINES)
def test_what_is_announced_of_a_sink_is_kept_as_it_is(action: str, rest: str) -> None:
    assert announced(f"{action}: id:0 key:'default.audio.sink'{rest}") == ("playback", rest)


@given(LINES.filter(lambda line: "default.audio" not in line))
def test_a_line_that_names_no_default_announces_nothing(line: str) -> None:
    assert announced(line) is None
