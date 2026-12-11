from aican_assistant_acp.domain.output import updates_of
from hypothesis import given
from hypothesis import strategies as st

values = st.none() | st.text() | st.lists(st.text()) | st.dictionaries(st.text(), st.text())
messages = st.dictionaries(st.sampled_from(["id", "method", "params"]), values)


@given(message=messages, sent=st.booleans())
def test_a_message_that_names_no_method_of_the_conversation_is_never_told(
    message: dict[str, object], *, sent: bool
) -> None:
    assert updates_of({**message, "method": "session/new"}, sent=sent) == ()


@given(st.lists(st.text()))
def test_a_prompt_is_told_once_per_block_in_order(blocks: list[str]) -> None:
    told = updates_of({"method": "session/prompt", "params": {"sessionId": "s", "prompt": blocks}}, sent=True)
    assert [params["update"] for params in told] == [
        {"sessionUpdate": "user_message_chunk", "content": block} for block in blocks
    ]


@given(st.dictionaries(st.text(), st.text()).map(lambda params: {"sessionId": "s", **params}))
def test_the_agent_s_update_is_told_whole(params: dict[str, object]) -> None:
    assert updates_of({"method": "session/update", "params": params}, sent=False) == (params,)
