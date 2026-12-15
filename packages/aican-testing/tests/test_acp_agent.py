import io
import json
import sys
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Final, cast, override

import anyio
import pytest
from aican_testing.acp_agent import BOOT, LAST_WORDS, MCP_ENVELOPE, SESSION_ID, Message, launch, run

INITIALIZE: Final[Message] = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}}
NEW_SESSION: Final[Message] = {
    "jsonrpc": "2.0",
    "id": 2,
    "method": "session/new",
    "params": {
        "cwd": "/",
        "mcpServers": [
            {"name": "voice", "serverId": "aican-voice", "type": "acp"},
            {"name": "tool-notes", "command": "notes", "args": [], "env": []},
        ],
    },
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


SUBAGENTS: Final[Message] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": 1, "clientCapabilities": {"subagents": {}}},
}
RECALL: Final[Message] = {"recall": {"remembered": "We met.", "fresh": "Hello."}}
REPLAYED: Final = [
    "user_message_chunk",
    "agent_message_chunk",
    "agent_message_chunk",
    "subagent_update",
    "tool_call",
    "agent_message_chunk",
]
SUBAGENT: Final[Mapping[str, str]] = {"id": "c1", "title": "Explore", "action": "Read", "message": "Done."}


pytestmark = pytest.mark.anyio

OVER_ACP: Final[Message] = {"acp": True, "http": False}
GRANT: Final = "granted"
HTTP_RESULTS: Final[Mapping[str, Message]] = {
    "initialize": {"protocolVersion": "2025-06-18", "instructions": "Be brief."},
    "tools/call": {"content": [{"type": "text", "text": "sent"}]},
}

type Received = tuple[str, str, Mapping[str, object]]


class Recording(HTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Answering)
        self.received: list[Received] = []


class Answering(BaseHTTPRequestHandler):
    @override
    def log_message(self, format: str, *args: object) -> None:
        del format, args

    def _received(self) -> Message:
        body = cast("Message", json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        params = cast("Mapping[str, object]", body.get("params", {}))
        details = {key: value for key, value in params.items() if key in {"name", "arguments"}}
        cast("Recording", self.server).received.append(
            (self.headers["Authorization"], cast("str", body["method"]), details)
        )
        return body

    def _answer(self, status: int, answer: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        _ = self.wfile.write(answer)

    def do_POST(self) -> None:
        body = self._received()
        if "id" not in body:
            self._answer(202, b"")
            return
        result = HTTP_RESULTS[cast("str", body["method"])]
        self._answer(200, json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result}).encode())


def answered_over_http(server: Recording, requests: int) -> None:
    for _ in range(requests):
        server.handle_request()


def declared_over_http(url: str) -> Message:
    authorization = {"name": "Authorization", "value": f"Bearer {GRANT}"}
    declared = {"name": "voice", "type": "http", "url": url, "headers": [authorization]}
    return {**NEW_SESSION, "params": {"cwd": "/", "mcpServers": [declared]}}


async def over_http(script: Message, requests: int) -> list[Received]:
    with Recording() as server:
        url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(anyio.to_thread.run_sync, answered_over_http, server, requests)
            _ = await anyio.to_thread.run_sync(played, script, declared_over_http(url), PROMPT)
        return server.received


def reloading(method: str, session_id: str) -> Message:
    return {"jsonrpc": "2.0", "id": 2, "method": method, "params": {"sessionId": session_id, "cwd": "/"}}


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


def sessions(sent: list[Message]) -> list[object]:
    return [
        cast("Mapping[str, object]", message["params"])["sessionId"]
        for message in sent
        if message.get("method") == "session/update"
    ]


def kinds(sent: list[Message]) -> list[object]:
    return [update["sessionUpdate"] for update in updates(sent)]


def updates(sent: list[Message]) -> list[Mapping[str, object]]:
    return [
        cast("Mapping[str, Mapping[str, object]]", message["params"])["update"]
        for message in sent
        if message.get("method") == "session/update"
    ]


def written(sent: list[Message]) -> str:
    return "".join(
        cast("Mapping[str, str]", update["content"])["text"]
        for update in updates(sent)
        if update["sessionUpdate"] == "agent_message_chunk"
    )


def called(sent: list[Message]) -> list[Mapping[str, object]]:
    return [
        cast("Mapping[str, Mapping[str, object]]", message["params"])["params"]
        for message in sent
        if message.get("method") == "mcp/message"
    ]


def spoken(sent: list[Message]) -> str:
    return "".join(
        cast("Mapping[str, str]", call["arguments"])["text"] for call in called(sent) if call.get("name") == "reply"
    )


def answered(asked: str, result: Message) -> Message:
    return {"jsonrpc": "2.0", "id": asked, "result": {"result": result}}


def text_result(text: str) -> Message:
    return {"content": [{"type": "text", "text": text}]}


def test_the_fake_agent_is_launched_by_this_interpreter() -> None:
    assert launch({"turn": []}) == (sys.executable, ("-c", BOOT, '{"turn": []}'))


def test_the_fake_agent_ends_with_its_input() -> None:
    assert played({}) == (0, [])


def test_the_fake_agent_speaks_the_protocol_of_its_script() -> None:
    _, sent = played({"protocol": 2}, INITIALIZE)
    capabilities: Message = {"loadSession": False, "sessionCapabilities": {}, "mcpCapabilities": OVER_ACP}
    assert results(sent) == [{"protocolVersion": 2, "agentCapabilities": capabilities, "authMethods": []}]


def test_the_fake_agent_opens_a_session_and_ends_a_turn() -> None:
    _, sent = played({"turn": [{"say": "Hello."}]}, INITIALIZE, NEW_SESSION, PROMPT, CLOSE)
    assert (spoken(sent), results(sent)[1:]) == ("Hello.", [{"sessionId": SESSION_ID}, {"stopReason": "end_turn"}, {}])


def test_the_fake_agent_says_the_servers_it_was_given() -> None:
    _, sent = played({"turn": [{"servers": True}]}, NEW_SESSION, PROMPT)
    assert spoken(sent) == "voice, tool-notes"


def branching(starts: str) -> Message:
    return {"turn": [{"when": {"starts": starts, "then": [{"say": "then"}], "otherwise": [{"say": "otherwise"}]}}]}


def test_the_fake_agent_takes_the_steps_of_a_prompt_that_starts_with_the_words_named() -> None:
    _, sent = played(branching("Hi"), NEW_SESSION, PROMPT)
    assert spoken(sent) == "then"


def test_the_fake_agent_takes_the_other_steps_of_a_prompt_that_does_not() -> None:
    _, sent = played(branching("Bye"), NEW_SESSION, PROMPT)
    assert spoken(sent) == "otherwise"


def test_the_fake_agent_pauses_between_steps() -> None:
    _, sent = played({"turn": [{"pause": 0.01}, {"say": "after"}]}, NEW_SESSION, PROMPT)
    assert spoken(sent) == "after"


def test_the_fake_agent_echoes_a_prompt_and_its_meta() -> None:
    _, sent = played({"turn": [{"echo": True}]}, PROMPT)
    assert spoken(sent) == 'Hi. {"interrupted": "true"}'


def test_the_fake_agent_says_the_meta_of_the_session_it_was_given() -> None:
    meta = {"claudeCode": {"options": {"settings": {"autoCompactEnabled": True}}}}
    opened = {**NEW_SESSION, "params": {**cast("Message", NEW_SESSION["params"]), "_meta": meta}}
    _, sent = played({"turn": [{"meta": True}]}, opened, PROMPT)
    assert spoken(sent) == json.dumps(meta)


def test_the_fake_agent_says_the_meta_of_the_capabilities_of_its_client() -> None:
    meta = {"terminal_output": True}
    initialized = {**INITIALIZE, "params": {"protocolVersion": 1, "clientCapabilities": {"_meta": meta}}}
    _, sent = played({"turn": [{"client_meta": True}]}, initialized, PROMPT)
    assert spoken(sent) == json.dumps(meta)


def test_the_fake_agent_says_no_meta_of_a_client_that_declares_none() -> None:
    _, sent = played({"turn": [{"client_meta": True}]}, INITIALIZE, PROMPT)
    assert spoken(sent) == "null"


def test_the_fake_agent_says_the_variables_of_its_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_FAKE_AGENT_SEES", "here")
    _, sent = played({"turn": [{"environment": ["AICAN_FAKE_AGENT_SEES", "AICAN_FAKE_AGENT_NEVER_GETS"]}]}, PROMPT)
    assert spoken(sent) == '{"AICAN_FAKE_AGENT_SEES": "here", "AICAN_FAKE_AGENT_NEVER_GETS": null}'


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
    _, sent = played({"turn": [ASK]}, NEW_SESSION, PROMPT, CANCEL, ALLOWED)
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


def test_the_fake_agent_tells_how_it_reloads_a_session() -> None:
    _, sent = played({"loads": True, "resumes": True}, INITIALIZE)
    capabilities: Message = {
        "loadSession": True,
        "sessionCapabilities": {"resume": {}},
        "mcpCapabilities": OVER_ACP,
    }
    assert results(sent) == [{"protocolVersion": 1, "agentCapabilities": capabilities, "authMethods": []}]


def test_the_fake_agent_replays_its_history_before_it_loads_a_session() -> None:
    _, sent = played({"history": "Before."}, reloading("session/load", SESSION_ID))
    assert (kinds(sent), results(sent)) == (
        [
            "user_message_chunk",
            "agent_message_chunk",
            "agent_message_chunk",
            "subagent_update",
            "tool_call",
            "agent_message_chunk",
        ],
        [{}],
    )


def test_the_fake_agent_resumes_a_session_without_its_history() -> None:
    _, sent = played({"turn": [RECALL]}, reloading("session/resume", SESSION_ID), PROMPT)
    assert spoken(sent) == "We met."


def dying(times: int, tally: Path) -> Message:
    return {"dies": {"times": times, "tally": str(tally)}, "turn": [RECALL]}


def test_the_fake_agent_dies_while_it_resumes_a_session_as_many_times_as_its_script_says(tmp_path: Path) -> None:
    assert played(dying(1, tmp_path / "tally"), reloading("session/resume", SESSION_ID), PROMPT) == (1, [])


def test_the_fake_agent_resumes_a_session_once_it_died_as_many_times_as_its_script_says(tmp_path: Path) -> None:
    _ = played(dying(1, tmp_path / "tally"), reloading("session/resume", SESSION_ID))
    _, sent = played(dying(1, tmp_path / "tally"), reloading("session/resume", SESSION_ID), PROMPT)
    assert spoken(sent) == "We met."


def test_the_fake_agent_writes_its_last_words_on_its_error_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = played(dying(1, tmp_path / "tally"), reloading("session/resume", SESSION_ID))
    assert capsys.readouterr().err == f"{LAST_WORDS}\n"


def test_the_fake_agent_knows_only_its_own_session() -> None:
    _, sent = played({}, reloading("session/load", "other"))
    assert results(sent) == [{"code": -32002, "message": "Resource not found"}]


def test_the_fake_agent_forgets_its_session_when_its_script_says_so() -> None:
    _, sent = played({"forgets": True}, reloading("session/resume", SESSION_ID))
    assert results(sent) == [{"code": -32002, "message": "Resource not found"}]


def test_the_fake_agent_remembers_nothing_in_a_new_session() -> None:
    _, sent = played({"turn": [RECALL]}, NEW_SESSION, PROMPT)
    assert spoken(sent) == "Hello."


def test_the_fake_agent_runs_a_subagent_as_a_tool_call_for_a_client_without_child_sessions() -> None:
    _, sent = played({"turn": [{"subagent": SUBAGENT}]}, INITIALIZE, PROMPT)
    assert kinds(sent) == ["tool_call", "tool_call_update", "tool_call_update"]


def test_the_fake_agent_runs_a_subagent_in_a_child_session() -> None:
    _, sent = played({"turn": [{"subagent": SUBAGENT}]}, SUBAGENTS, PROMPT)
    assert list(zip(kinds(sent), sessions(sent), strict=True)) == [
        ("subagent_update", SESSION_ID),
        ("tool_call", "c1"),
        ("agent_message_chunk", "c1"),
        ("subagent_update", SESSION_ID),
    ]


COMPACTION: Final[Message] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": 1, "clientCapabilities": {"session": {"compaction": {}}}},
}


def test_the_fake_agent_compacts_its_context_as_a_tool_call_for_a_client_without_compaction() -> None:
    _, sent = played({"turn": [{"compact": 0}]}, INITIALIZE, PROMPT)
    assert kinds(sent) == ["tool_call", "tool_call_update", "tool_call_update"]


def test_the_fake_agent_tells_a_client_with_compaction_when_it_compacts_its_context() -> None:
    _, sent = played({"turn": [{"compact": 0}]}, COMPACTION, PROMPT)
    assert [update["status"] for update in updates(sent)] == ["in_progress", "completed"]


def test_the_fake_agent_ends_a_background_subagent_after_the_turn() -> None:
    _, sent = played({"turn": [{"subagent": {**SUBAGENT, "background": "yes"}}]}, SUBAGENTS, PROMPT)
    assert (results(sent[-2:-1]), kinds(sent[-1:])) == ([{"stopReason": "end_turn"}], ["subagent_update"])


def test_the_fake_agent_speaks_through_the_server_declared_over_acp() -> None:
    _, sent = played({"turn": [{"say": "Hello."}]}, NEW_SESSION, PROMPT)
    requests = [message["params"] for message in sent if message.get("method") == "mcp/message"]
    assert [cast("Mapping[str, object]", request)["serverId"] for request in requests] == ["aican-voice"]


def test_the_fake_agent_without_a_server_over_acp_calls_none_by_name() -> None:
    _, sent = played({"turn": [{"say": "Hello."}]}, PROMPT)
    requests = [message["params"] for message in sent if message.get("method") == "mcp/message"]
    assert [cast("Mapping[str, object]", request)["serverId"] for request in requests] == [""]


@pytest.mark.parametrize(
    ("transport", "taken"), [("http", {"acp": False, "http": True}), ("none", {"acp": False, "http": False})]
)
def test_the_fake_agent_takes_the_mcp_servers_its_script_says(transport: str, taken: Message) -> None:
    _, sent = played({"mcp": transport}, INITIALIZE)
    capabilities: Message = {"loadSession": False, "sessionCapabilities": {}, "mcpCapabilities": taken}
    assert results(sent) == [{"protocolVersion": 1, "agentCapabilities": capabilities, "authMethods": []}]


async def test_the_fake_agent_speaks_through_the_server_declared_over_http() -> None:
    received = await over_http({"mcp": "http", "turn": [{"say": "Hello."}]}, 3)
    assert received == [
        ("Bearer granted", "initialize", {}),
        ("Bearer granted", "notifications/initialized", {}),
        ("Bearer granted", "tools/call", {"name": "reply", "arguments": {"text": "Hello."}}),
    ]


async def test_the_fake_agent_sends_the_token_its_script_forges() -> None:
    received = await over_http({"mcp": "http", "token": "forged", "turn": [{"say": "Hello."}]}, 3)
    assert {authorization for authorization, _, _ in received} == {"Bearer forged"}


async def test_the_fake_agent_says_the_instructions_its_server_over_http_gives_once_it_is_initialized() -> None:
    received = await over_http({"mcp": "http", "turn": [{"instructions": True}, {"say": "Again."}]}, 4)
    assert [arguments for _, method, arguments in received if method == "tools/call"] == [
        {"name": "reply", "arguments": {"text": "Be brief."}},
        {"name": "reply", "arguments": {"text": "Again."}},
    ]


def test_the_fake_agent_writes_text_without_saying_it() -> None:
    _, sent = played({"turn": [{"write": "Found it."}]}, PROMPT)
    assert (written(sent), spoken(sent)) == ("Found it.", "")


def test_the_fake_agent_writes_until_it_is_asked_how_many_prompts_came_before() -> None:
    question: Message = {
        **PROMPT,
        "params": {**cast("Message", PROMPT["params"]), "prompt": [{"type": "text", "text": "How many?"}]},
    }
    _, sent = played({"turn": [{"count": {"text": "Found it.", "question": "How many?"}}]}, PROMPT, PROMPT, question)
    assert (written(sent), spoken(sent)) == ("Found it.Found it.", "2")


def test_the_fake_agent_says_goodbye_through_the_end_of_the_session() -> None:
    _, sent = played({"turn": [{"goodbye": "Bye."}]}, PROMPT)
    assert called(sent)[0] == {"name": "end_session", "arguments": {"text": "Bye."}, "_meta": MCP_ENVELOPE}


def test_the_fake_agent_says_what_the_board_holds() -> None:
    _, sent = played({"turn": [{"board": True}]}, PROMPT, answered("asked-1", text_result("Nobody.")))
    assert spoken(sent) == "Nobody."


def test_the_fake_agent_plays_a_clip() -> None:
    _, sent = played({"turn": [{"play": {"path": "/clips/a.wav", "label": "Here."}}]}, PROMPT)
    assert called(sent)[0]["arguments"] == {"path": "/clips/a.wav", "label": "Here."}


def test_the_fake_agent_stops_the_clip() -> None:
    _, sent = played({"turn": [{"stop_clip": True}]}, PROMPT)
    assert called(sent)[0]["name"] == "stop_clip"


def test_the_fake_agent_says_the_instructions_its_server_gives() -> None:
    _, sent = played({"turn": [{"instructions": True}]}, PROMPT, answered("asked-1", {"instructions": "Be brief."}))
    assert spoken(sent) == "Be brief."


def test_the_fake_agent_calls_the_server_its_script_names() -> None:
    _, sent = played({"server": "elsewhere", "turn": [{"say": "Hello."}]}, NEW_SESSION, PROMPT)
    requests = [message["params"] for message in sent if message.get("method") == "mcp/message"]
    assert [cast("Mapping[str, object]", request)["serverId"] for request in requests] == ["elsewhere"]


def test_a_notification_of_the_script_is_sent_as_it_is() -> None:
    notification = {"method": "auth/status_update", "params": {"state": "authenticated"}}
    _, sent = played({"turn": [{"notification": notification}]}, PROMPT)
    assert {"jsonrpc": "2.0", **notification} in sent


def test_the_fake_agent_says_what_it_listens_to() -> None:
    answer = answered("asked-1", text_result("listening to Jazz"))
    _, sent = played({"turn": [{"listen": {"name": "Jazz"}}]}, PROMPT, answer)
    assert (called(sent)[0]["arguments"], spoken(sent)) == ({"name": "Jazz"}, "listening to Jazz")
