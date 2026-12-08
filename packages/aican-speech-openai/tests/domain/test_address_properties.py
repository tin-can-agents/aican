from aican_speech_openai.domain.address import HOSTS, PORT, launches, served_here
from hypothesis import given
from hypothesis import strategies as st


@given(st.one_of(st.none(), st.text()), st.one_of(st.none(), st.integers()))
def test_an_address_is_here_only_on_a_host_of_this_machine_at_the_port_of_the_script(
    host: str | None, port: int | None
) -> None:
    assert served_here(host, port) == (host in HOSTS and port == PORT)


@given(asked=st.one_of(st.none(), st.booleans()), here=st.booleans())
def test_a_launch_follows_what_was_asked_or_else_the_address(*, asked: bool | None, here: bool) -> None:
    assert launches(asked=asked, here=here) == (here if asked is None else asked)
