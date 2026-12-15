import http.client
import json
import os
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, TYPE_CHECKING, Final, cast
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

SESSION_ID: Final = "scripted"
METHOD_NOT_FOUND: Final = -32601
INTERNAL_ERROR: Final = -32603
RESOURCE_NOT_FOUND: Final = -32002
LATER: Final = 0.3
DEATH: Final = 1
LAST_WORDS: Final = "the scripted agent dies while it resumes its session"
BOOT: Final = "import sys; from aican_testing.acp_agent import run; run(sys.argv[1:], sys.stdin, sys.stdout)"
MCP_ENVELOPE: Final = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientInfo": {"name": "scripted-agent", "version": "1.0.0"},
    "io.modelcontextprotocol/clientCapabilities": {},
}
HTTP_PROTOCOL: Final = "2025-06-18"
HTTP_TIMEOUT: Final = 10.0
CLIENT_INFO: Final = {"name": "scripted-agent", "version": "1.0.0"}
OPTIONS: Final = (
    {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
    {"optionId": "reject", "name": "Reject", "kind": "reject_once"},
)

type Message = dict[str, object]


def launch(script: Mapping[str, object]) -> tuple[str, tuple[str, ...]]:
    return sys.executable, ("-c", BOOT, json.dumps(script))


@dataclass(slots=True, kw_only=True)
class Wire:
    stdin: IO[str]
    stdout: IO[str]
    queued: deque[Message] = field(default_factory=deque)
    asked: int = 0

    def send(self, message: Message) -> None:
        _ = self.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.stdout.flush()

    def _read(self) -> Message | None:
        line = self.stdin.readline()
        return cast("Message", json.loads(line)) if line else None

    def receive(self) -> Message | None:
        return self.queued.popleft() if self.queued else self._read()

    def ask(self, method: str, params: Message) -> Message | None:
        self.asked += 1
        self.send({"id": f"asked-{self.asked}", "method": method, "params": params})
        while (message := self._read()) is not None:
            if message.get("id") == f"asked-{self.asked}" and "method" not in message:
                return message
            self.queued.append(message)
        return None

    def update(self, update: Message, session_id: str = SESSION_ID) -> None:
        self.send({"method": "session/update", "params": {"sessionId": session_id, "update": update}})


def _chunk(text: str) -> Message:
    return {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}}


def _write(wire: Wire, text: str) -> None:
    half = len(text) // 2
    wire.update(_chunk(text[:half]))
    wire.update(_chunk(text[half:]))


@dataclass(frozen=True, slots=True, kw_only=True)
class Endpoint:
    url: str
    headers: Mapping[str, str]


def posted(endpoint: Endpoint, body: Message) -> Message:
    url = urlsplit(endpoint.url)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": HTTP_PROTOCOL,
        **endpoint.headers,
    }
    connection = http.client.HTTPConnection(url.hostname or "", url.port, timeout=HTTP_TIMEOUT)
    try:
        connection.request("POST", url.path, json.dumps({"jsonrpc": "2.0", **body}), headers)
        answered = connection.getresponse().read()
    finally:
        connection.close()
    return cast("Message", json.loads(answered)) if answered.startswith(b"{") else {}


def _http_endpoint(server: Mapping[str, object], token: object) -> Endpoint:
    headers = {header["name"]: header["value"] for header in cast("list[Mapping[str, str]]", server["headers"])}
    forged = {"Authorization": f"Bearer {token}"} if isinstance(token, str) else {}
    return Endpoint(url=cast("str", server["url"]), headers={**headers, **forged})


def _result(response: Message | None) -> Mapping[str, object]:
    carried = cast("Mapping[str, Mapping[str, object]]", (response or {}).get("result", {}))
    return carried.get("result", {})


def _text_of(result: Mapping[str, object]) -> str:
    content = cast("Sequence[Mapping[str, str]]", result.get("content", []))
    return " ".join(block["text"] for block in content)


def _tool(wire: Wire, tool: Mapping[str, str]) -> None:
    tool_call_id = tool["id"]
    wire.update({"sessionUpdate": "tool_call", "toolCallId": tool_call_id, "title": tool["title"], "status": "pending"})
    wire.update(
        {"sessionUpdate": "tool_call_update", "toolCallId": tool_call_id, "status": "in_progress", "title": "working"}
    )
    wire.update(
        {
            "sessionUpdate": "tool_call_update",
            "toolCallId": tool_call_id,
            "status": "completed",
            "content": [{"type": "content", "content": {"type": "text", "text": tool["content"]}}],
        }
    )


def _compaction(status: str) -> Message:
    return {"sessionUpdate": "compaction_update", "compactionId": "compaction-1", "status": status}


def _child_state(child: str, state: Message) -> Message:
    return {"sessionUpdate": "subagent_update", "sessionId": child, "state": state}


def _subagent(wire: Wire, subagent: Mapping[str, str]) -> None:
    child = subagent["id"]
    wire.update({**_child_state(child, {"state": "running"}), "title": subagent["title"]})
    wire.update({"sessionUpdate": "tool_call", "toolCallId": f"{child}-1", "title": subagent["action"]}, child)
    wire.update(_chunk(subagent["message"]), child)


def _subagent_ends(wire: Wire, subagent: Mapping[str, str]) -> None:
    wire.update(_child_state(subagent["id"], {"state": "idle", "stopReason": "end_turn"}))


def _replay(wire: Wire, history: str) -> None:
    wire.update({"sessionUpdate": "user_message_chunk", "content": {"type": "text", "text": history}})
    _write(wire, history)
    _subagent(wire, {"id": "replayed", "title": "Replayed", "action": "Read", "message": history})


def _allowed(response: Message | None) -> bool:
    result = cast("Mapping[str, Mapping[str, str]]", (response or {}).get("result", {}))
    return result.get("outcome", {}).get("optionId") == "allow"


def _permitted(wire: Wire, step: Mapping[str, object]) -> bool:
    tool_call = {"toolCallId": f"tool-{wire.asked + 1}", **cast("Message", step["ask"])}
    response = wire.ask(
        "session/request_permission",
        {
            "sessionId": step.get("session", SESSION_ID),
            "toolCall": tool_call,
            "options": step.get("options", list(OPTIONS)),
        },
    )
    return _allowed(response)


def _echo(message: Message) -> str:
    params = cast("Mapping[str, object]", message["params"])
    blocks = cast("Sequence[Mapping[str, str]]", params["prompt"])
    return " ".join([*(block["text"] for block in blocks), json.dumps(params.get("_meta") or {}, sort_keys=True)])


def _dying(dies: Mapping[str, object] | None) -> bool:
    if dies is None:
        return False
    tally = Path(cast("str", dies["tally"]))
    deaths = len(tally.read_text(encoding="utf-8")) if tally.exists() else 0
    if deaths >= cast("int", dies["times"]):
        return False
    with tally.open("a", encoding="utf-8") as counted:
        _ = counted.write("x")
    _ = sys.stderr.write(f"{LAST_WORDS}\n")
    _ = sys.stderr.flush()
    return True


def _error(message: Message, code: int, text: str) -> Message:
    return {"id": message["id"], "error": {"code": code, "message": text}}


@dataclass(slots=True, kw_only=True)
class Agent:
    script: Mapping[str, object]
    wire: Wire
    servers: list[str] = field(default_factory=list)
    voice: str | None = None
    endpoint: Endpoint | None = None
    instructions: str | None = None
    cancelled: bool = False
    subagents: bool = False
    compaction: bool = False
    reloaded: bool = False
    prompts: int = 0
    later: list[Mapping[str, str]] = field(default_factory=list)
    session_meta: object = None
    client_meta: object = None

    def _opened(self, endpoint: Endpoint) -> str:
        if self.instructions is None:
            started = {"protocolVersion": HTTP_PROTOCOL, "capabilities": {}, "clientInfo": CLIENT_INFO}
            initialized = posted(endpoint, {"id": "initialize", "method": "initialize", "params": started})
            self.instructions = cast("str", cast("Message", initialized.get("result", {})).get("instructions", ""))
            _ = posted(endpoint, {"method": "notifications/initialized"})
        return self.instructions

    def _over_http(self, endpoint: Endpoint, method: str, params: Message) -> Mapping[str, object]:
        _ = self._opened(endpoint)
        answered = posted(endpoint, {"id": f"mcp-{self.wire.asked}", "method": method, "params": params})
        return cast("Mapping[str, object]", answered.get("result", {}))

    def _discovered(self) -> str:
        if self.endpoint is None:
            return cast("str", self._mcp("server/discover", {}).get("instructions", ""))
        return self._opened(self.endpoint)

    def _mcp(self, method: str, params: Message) -> Mapping[str, object]:
        if self.endpoint is not None:
            return self._over_http(self.endpoint, method, params)
        server = cast("str", self.script.get("server", self.voice or ""))
        request = {"serverId": server, "requestId": f"mcp-{self.wire.asked + 1}", "method": method}
        response = self.wire.ask("mcp/message", {**request, "params": {**params, "_meta": MCP_ENVELOPE}})
        return _result(response)

    def _call(self, tool: str, arguments: Message) -> str:
        return _text_of(self._mcp("tools/call", {"name": tool, "arguments": arguments}))

    def _say(self, text: str) -> None:
        _ = self._call("reply", {"text": text})

    def _ask(self, step: Mapping[str, object]) -> None:
        self._say(cast("str", step["granted"] if _permitted(self.wire, step) else step["refused"]))

    def _counted(self, step: Mapping[str, str], message: Message) -> None:
        if _echo(message).startswith(step["question"]):
            self._say(str(self.prompts - 1))
        else:
            _write(self.wire, step["text"])

    def _spoken(self, step: Mapping[str, object], message: Message) -> None:
        if "say" in step:
            self._say(cast("str", step["say"]))
        if "write" in step:
            _write(self.wire, cast("str", step["write"]))
        if "count" in step:
            self._counted(cast("Mapping[str, str]", step["count"]), message)
        if "environment" in step:
            self._say(json.dumps({name: os.environ.get(name) for name in cast("Sequence[str]", step["environment"])}))

    def _voiced(self, step: Mapping[str, object]) -> None:
        if "goodbye" in step:
            _ = self._call("end_session", {"text": cast("str", step["goodbye"])})
        if "board" in step:
            self._say(self._call("board", {}))
        if "play" in step:
            _ = self._call("play", cast("Message", step["play"]))
        if "stop_clip" in step:
            _ = self._call("stop_clip", {})
        if "instructions" in step:
            self._say(self._discovered())
        if "listen" in step:
            self._say(self._call("listen", cast("Message", step["listen"])))

    def _declared_meta(self, step: Mapping[str, object]) -> None:
        if "meta" in step:
            self._say(json.dumps(self.session_meta))
        if "client_meta" in step:
            self._say(json.dumps(self.client_meta))

    def _run_subagent(self, subagent: Mapping[str, str]) -> None:
        if not self.subagents:
            tool = {"id": subagent["id"], "title": subagent["title"], "content": subagent["message"]}
            _tool(self.wire, tool)
            return
        _subagent(self.wire, subagent)
        if subagent.get("background"):
            self.later.append(subagent)
        else:
            _subagent_ends(self.wire, subagent)

    def _branched(self, when: Mapping[str, object], message: Message) -> None:
        chosen = when["then"] if _echo(message).startswith(cast("str", when["starts"])) else when["otherwise"]
        for each in cast("Sequence[Mapping[str, object]]", chosen):
            _ = self._step(each, message)

    def _step(self, step: Mapping[str, object], message: Message) -> int | None:
        if "crash" in step:
            return cast("int", step["crash"])
        if "when" in step:
            self._branched(cast("Mapping[str, object]", step["when"]), message)
        self._spoken(step, message)
        if "servers" in step:
            self._say(", ".join(self.servers))
        if "echo" in step:
            self._say(_echo(message))
        self._declared_meta(step)
        if "cancelled" in step:
            self._say("cancelled" if self.cancelled else "running")
        if "update" in step:
            self.wire.update(cast("Message", step["update"]))
        if "notification" in step:
            self.wire.send(cast("Message", step["notification"]))
        if "tool" in step:
            _tool(self.wire, cast("Mapping[str, str]", step["tool"]))
        if "ask" in step:
            self._ask(step)
        self._voiced(step)
        self._remembered(step)
        return None

    def _compact(self, seconds: float) -> None:
        if not self.compaction:
            _tool(self.wire, {"id": "compaction-1", "title": "Compact conversation", "content": ""})
            return
        self.wire.update(_compaction("in_progress"))
        time.sleep(seconds)
        self.wire.update(_compaction("completed"))

    def _remembered(self, step: Mapping[str, object]) -> None:
        if "pause" in step:
            time.sleep(cast("float", step["pause"]))
        if "compact" in step:
            self._compact(cast("float", step["compact"]))
        if "subagent" in step:
            self._run_subagent(cast("Mapping[str, str]", step["subagent"]))
        if "recall" in step:
            recall = cast("Mapping[str, str]", step["recall"])
            self._say(recall["remembered" if self.reloaded else "fresh"])

    def _turn(self, message: Message) -> int | None:
        self.prompts += 1
        if self.script.get("refuses"):
            self.wire.send(_error(message, INTERNAL_ERROR, "the prompt is refused"))
            return None
        for step in cast("Sequence[Mapping[str, object]]", self.script.get("turn", [])):
            status = self._step(step, message)
            if status is not None:
                return status
        self.wire.send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        while self.later:
            time.sleep(LATER)
            _subagent_ends(self.wire, self.later.pop(0))
        return None

    def _initialize(self, message: Message) -> None:
        params = cast("Mapping[str, Mapping[str, object]]", message["params"])
        client = params.get("clientCapabilities", {})
        self.subagents = client.get("subagents") is not None
        self.compaction = "compaction" in cast("Message", client.get("session", {}))
        self.client_meta = client.get("_meta")
        sessions: Message = {"resume": {}} if self.script.get("resumes") else {}
        capabilities: Message = {
            "loadSession": bool(self.script.get("loads")),
            "sessionCapabilities": sessions,
            "mcpCapabilities": {transport: transport == self.script.get("mcp", "acp") for transport in ("acp", "http")},
        }
        result: Message = {
            "protocolVersion": self.script.get("protocol", 1),
            "agentCapabilities": capabilities,
            "authMethods": [],
        }
        self.wire.send({"id": message["id"], "result": result})

    def _reload(self, message: Message, *, replayed: bool) -> None:
        params = cast("Mapping[str, object]", message["params"])
        if self.script.get("forgets") or params.get("sessionId") != SESSION_ID:
            self.wire.send(_error(message, RESOURCE_NOT_FOUND, "Resource not found"))
            return
        self._declared(message)
        if replayed:
            _replay(self.wire, cast("str", self.script.get("history", "")))
        self.reloaded = True
        self.wire.send({"id": message["id"], "result": {}})

    def _declared(self, message: Message) -> None:
        params = cast("Mapping[str, list[Mapping[str, object]]]", message["params"])
        declared = params.get("mcpServers", [])
        self.servers = [cast("str", server["name"]) for server in declared]
        self.session_meta = cast("Mapping[str, object]", params).get("_meta")
        over_acp = [cast("str", server["serverId"]) for server in declared if server.get("type") == "acp"]
        self.voice = over_acp[0] if over_acp else None
        over_http = [
            _http_endpoint(server, self.script.get("token")) for server in declared if server.get("type") == "http"
        ]
        self.endpoint = over_http[0] if over_http else None

    def _resumed(self, message: Message) -> int | None:
        if _dying(cast("Mapping[str, object] | None", self.script.get("dies"))):
            return DEATH
        self._reload(message, replayed=False)
        return None

    def _new_session(self, message: Message) -> None:
        self._declared(message)
        self.wire.send({"id": message["id"], "result": {"sessionId": SESSION_ID}})

    def answer(self, message: Message) -> int | None:
        match message.get("method"):
            case "initialize":
                self._initialize(message)
            case "session/new":
                self._new_session(message)
            case "session/load":
                self._reload(message, replayed=True)
            case "session/resume":
                return self._resumed(message)
            case "session/prompt":
                return self._turn(message)
            case "session/close" if self.script.get("closes") == "exit":
                return 0
            case "session/close" if self.script.get("closes", True):
                self.wire.send({"id": message["id"], "result": {}})
            case "session/cancel":
                self.cancelled = True
            case _ if "id" in message:
                self.wire.send(_error(message, METHOD_NOT_FOUND, "Method not found"))
            case _:
                pass
        return None


def play(script: Mapping[str, object], wire: Wire) -> int:
    agent = Agent(script=script, wire=wire)
    while (message := wire.receive()) is not None:
        status = agent.answer(message)
        if status is not None:
            return status
    return 0


def run(arguments: Sequence[str], stdin: IO[str], stdout: IO[str]) -> None:
    script = cast("Mapping[str, object]", json.loads(arguments[0]))
    raise SystemExit(play(script, Wire(stdin=stdin, stdout=stdout)))
