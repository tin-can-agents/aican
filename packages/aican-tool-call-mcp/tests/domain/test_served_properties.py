from aican_tool_call_mcp.domain.served import Offered, unaccepted
from hypothesis import given
from hypothesis import strategies as st

OFFERED = st.builds(
    Offered,
    name=st.sampled_from(["start", "stop"]),
    parameters=st.dictionaries(st.sampled_from(["type", "required"]), st.text(max_size=2)),
)


@given(OFFERED, st.lists(OFFERED).map(tuple))
def test_only_a_tool_offered_as_it_was_accepted_is_called(accepted: Offered, offered: tuple[Offered, ...]) -> None:
    assert (unaccepted(accepted, offered) is None) == (accepted in offered)
