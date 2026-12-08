import io
import json
import sys
from collections.abc import Mapping
from typing import Final, cast

import pytest
from aican_testing.acp_agent import BOOT, SESSION_ID, Message, launch, run

INITIALIZE: Final[Message] = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}}
NEW_SESSION: Final[Message] = {
    "jsonrpc": "2.0",
    "id": 2,
    "method": "session/new",
    "params": {"cwd": "/", "mcpServers": [{"name": "tool-notes", "command": "notes", "args": [], "env": []}]},
}
PROMPT: Final[Message] = {
    "jsonrpc": "2.0",
    "id": 3,
    "method": "session/prompt",
    "params": {"sessionId": SESSION_ID, "prompt": [{"type": "text", "text": "Hi."}], "_meta": {"interrupted": "true"}},
}
CLOSE: Final[Message] = {"jsonrpc": "2.0", "id": 4, "method": "session/close", "params": {"sessionId": SESSION_ID}}
CANCEL: Final[Message] = {"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": SESSION_ID}}
ALLOWED: Final[Message] = {
    "jsonrpc": "2.0",
    "id": "asked-1",
    "result": {"outcome": {"outcome": "selected", "optionId": "allow"}},
}
ASK: Final[Message] = {
    "ask": {"title": "`ls`", "kind": "execute", "rawInput": {"command": "ls"}},
    "granted": "ran",
    "refused": "no",
}


def played(script: Message, *messages: Message) -> tuple[int | str | None, list[Message]]:
    stdout = io.StringIO()
    stdin = io.StringIO("".join(json.dumps(message) + "\n" for message in messages))
    with pytest.raises(SystemExit) as ended:
        run([json.dumps(script)], stdin, stdout)
    return ended.value.code, [cast("Message", json.loads(line)) for line in stdout.getvalue().splitlines()]


def results(sent: list[Message]) -> list[object]:
    return [
        message.get("result", message.get("error")) for message in sent if "id" in message and "method" not in message
    ]


def updates(sent: list[Message]) -> list[Mapping[str, object]]:
    return [
        cast("Mapping[str, Mapping[str, object]]", message["params"])["update"]
        for message in sent
        if message.get("method") == "session/update"
    ]


def spoken(sent: list[Message]) -> str:
    return "".join(
        cast("Mapping[str, str]", update["content"])["text"]
        for update in updates(sent)
        if update["sessionUpdate"] == "agent_message_chunk"
    )


def test_the_fake_agent_is_launched_by_this_interpreter() -> None:
    assert launch({"turn": []}) == (sys.executable, ("-c", BOOT, '{"turn": []}'))


def test_the_fake_agent_ends_with_its_input() -> None:
    assert played({}) == (0, [])


def test_the_fake_agent_speaks_the_protocol_of_its_script() -> None:
    _, sent = played({"protocol": 2}, INITIALIZE)
    assert results(sent) == [{"protocolVersion": 2, "agentCapabilities": {}, "authMethods": []}]


def test_the_fake_agent_opens_a_session_and_ends_a_turn() -> None:
    _, sent = played({"turn": [{"say": "Hello."}]}, INITIALIZE, NEW_SESSION, PROMPT, CLOSE)
    assert (spoken(sent), results(sent)[1:]) == ("Hello.", [{"sessionId": SESSION_ID}, {"stopReason": "end_turn"}, {}])


def test_the_fake_agent_says_the_servers_it_was_given() -> None:
    _, sent = played({"turn": [{"servers": True}]}, NEW_SESSION, PROMPT)
    assert spoken(sent) == "tool-notes"


def test_the_fake_agent_echoes_a_prompt_and_its_meta() -> None:
    _, sent = played({"turn": [{"echo": True}]}, PROMPT)
    assert spoken(sent) == 'Hi. {"interrupted": "true"}'


def test_the_fake_agent_says_whether_it_was_cancelled() -> None:
    _, sent = played({"turn": [{"cancelled": True}]}, PROMPT, CANCEL, PROMPT)
    assert spoken(sent) == "runningcancelled"


def test_the_fake_agent_sends_an_update_of_its_script() -> None:
    update: Message = {"sessionUpdate": "agent_thought_chunk", "content": {"type": "text", "text": "hmm"}}
    _, sent = played({"turn": [{"update": update}]}, PROMPT)
    assert updates(sent) == [update]


def test_the_fake_agent_calls_a_tool_to_its_completion() -> None:
    _, sent = played({"turn": [{"tool": {"id": "t1", "title": "Read", "content": "Done."}}]}, PROMPT)
    assert [update["status"] for update in updates(sent)] == ["pending", "in_progress", "completed"]


def test_the_fake_agent_says_what_it_was_granted() -> None:
    _, sent = played({"turn": [ASK]}, PROMPT, CANCEL, ALLOWED)
    assert spoken(sent) == "ran"


def test_the_fake_agent_says_what_it_was_refused() -> None:
    refused: Message = {"jsonrpc": "2.0", "id": "asked-1", "result": {"outcome": {"outcome": "cancelled"}}}
    _, sent = played({"turn": [ASK]}, PROMPT, refused)
    assert spoken(sent) == "no"


def test_the_fake_agent_takes_an_unanswered_request_for_a_refusal() -> None:
    _, sent = played({"turn": [ASK]}, PROMPT)
    assert spoken(sent) == "no"


def test_the_fake_agent_crashes_with_the_status_of_its_script() -> None:
    assert played({"turn": [{"crash": 3}, {"say": "never"}]}, PROMPT) == (3, [])


def test_the_fake_agent_refuses_prompts_when_its_script_says_so() -> None:
    _, sent = played({"refuses": True}, PROMPT)
    assert results(sent) == [{"code": -32603, "message": "the prompt is refused"}]


def test_the_fake_agent_that_cannot_close_a_session_says_so() -> None:
    _, sent = played({"closes": False}, CLOSE)
    assert results(sent) == [{"code": -32601, "message": "Method not found"}]


def test_the_fake_agent_ends_on_a_close_when_its_script_says_so() -> None:
    assert played({"closes": "exit"}, CLOSE, PROMPT) == (0, [])


def test_the_fake_agent_ignores_a_notification_it_does_not_know() -> None:
    assert played({}, {"jsonrpc": "2.0", "method": "session/other", "params": {}}) == (0, [])
