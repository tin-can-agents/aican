import pytest
from aican_assistant_acp.domain.output import session_of, updates_of

UPDATE: dict[str, object] = {"sessionId": "s", "update": {"sessionUpdate": "plan", "entries": []}, "_meta": {"a": 1}}
HELLO = {"type": "text", "text": "Hello."}
IMAGE = {"type": "image", "data": ""}


def said(block: object) -> dict[str, object]:
    return {"sessionId": "s", "update": {"sessionUpdate": "user_message_chunk", "content": block}}


def test_an_update_of_the_agent_is_told_as_it_is() -> None:
    assert updates_of({"method": "session/update", "params": UPDATE}, sent=False) == (UPDATE,)


def test_a_prompt_is_told_as_a_message_of_the_user_for_each_of_its_blocks() -> None:
    prompt = {"method": "session/prompt", "params": {"sessionId": "s", "prompt": [HELLO, IMAGE]}}
    assert updates_of(prompt, sent=True) == (said(HELLO), said(IMAGE))


def test_an_update_the_bridge_would_send_is_not_the_agent_s() -> None:
    assert updates_of({"method": "session/update", "params": UPDATE}, sent=True) == ()


def test_a_prompt_the_agent_would_send_is_not_the_user_s() -> None:
    assert updates_of({"method": "session/prompt", "params": {"sessionId": "s", "prompt": [HELLO]}}, sent=False) == ()


@pytest.mark.parametrize("sent", [True, False])
@pytest.mark.parametrize("method", ["session/new", "session/request_permission", "mcp/message", None])
def test_no_other_message_is_told(method: str | None, *, sent: bool) -> None:
    assert updates_of({"method": method, "params": UPDATE}, sent=sent) == ()


@pytest.mark.parametrize("params", [None, [], "text", {}])
def test_a_malformed_message_is_not_told(params: object) -> None:
    assert updates_of({"method": "session/update", "params": params}, sent=False) == ()


@pytest.mark.parametrize("prompt", [None, "text", {}])
def test_a_malformed_prompt_is_not_told(prompt: object) -> None:
    assert updates_of({"method": "session/prompt", "params": {"sessionId": "s", "prompt": prompt}}, sent=True) == ()


def test_the_session_of_an_update_is_the_one_it_names() -> None:
    assert session_of(UPDATE) == "s"
