import json
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from typing import IO, TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

SESSION_ID: Final = "scripted"
METHOD_NOT_FOUND: Final = -32601
INTERNAL_ERROR: Final = -32603
RESOURCE_NOT_FOUND: Final = -32002
LATER: Final = 0.3
BOOT: Final = "import sys; from aican_testing.acp_agent import run; run(sys.argv[1:], sys.stdin, sys.stdout)"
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


def _say(wire: Wire, text: str) -> None:
    half = len(text) // 2
    wire.update(_chunk(text[:half]))
    wire.update(_chunk(text[half:]))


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
    _say(wire, history)
    _subagent(wire, {"id": "replayed", "title": "Replayed", "action": "Read", "message": history})


def _allowed(response: Message | None) -> bool:
    result = cast("Mapping[str, Mapping[str, str]]", (response or {}).get("result", {}))
    return result.get("outcome", {}).get("optionId") == "allow"


def _ask(wire: Wire, step: Mapping[str, object]) -> None:
    tool_call = {"toolCallId": f"tool-{wire.asked + 1}", **cast("Message", step["ask"])}
    response = wire.ask(
        "session/request_permission",
        {"sessionId": SESSION_ID, "toolCall": tool_call, "options": step.get("options", list(OPTIONS))},
    )
    _say(wire, cast("str", step["granted"] if _allowed(response) else step["refused"]))


def _echo(message: Message) -> str:
    params = cast("Mapping[str, object]", message["params"])
    blocks = cast("Sequence[Mapping[str, str]]", params["prompt"])
    return " ".join([*(block["text"] for block in blocks), json.dumps(params.get("_meta") or {}, sort_keys=True)])


def _error(message: Message, code: int, text: str) -> Message:
    return {"id": message["id"], "error": {"code": code, "message": text}}


@dataclass(slots=True, kw_only=True)
class Agent:
    script: Mapping[str, object]
    wire: Wire
    servers: list[str] = field(default_factory=list)
    cancelled: bool = False
    subagents: bool = False
    reloaded: bool = False
    later: list[Mapping[str, str]] = field(default_factory=list)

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

    def _step(self, step: Mapping[str, object], message: Message) -> int | None:
        if "crash" in step:
            return cast("int", step["crash"])
        if "say" in step:
            _say(self.wire, cast("str", step["say"]))
        if "servers" in step:
            _say(self.wire, ", ".join(self.servers))
        if "echo" in step:
            _say(self.wire, _echo(message))
        if "cancelled" in step:
            _say(self.wire, "cancelled" if self.cancelled else "running")
        if "update" in step:
            self.wire.update(cast("Message", step["update"]))
        if "tool" in step:
            _tool(self.wire, cast("Mapping[str, str]", step["tool"]))
        if "ask" in step:
            _ask(self.wire, step)
        self._remembered(step)
        return None

    def _remembered(self, step: Mapping[str, object]) -> None:
        if "subagent" in step:
            self._run_subagent(cast("Mapping[str, str]", step["subagent"]))
        if "recall" in step:
            recall = cast("Mapping[str, str]", step["recall"])
            _say(self.wire, recall["remembered" if self.reloaded else "fresh"])

    def _turn(self, message: Message) -> int | None:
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
        self.subagents = params.get("clientCapabilities", {}).get("subagents") is not None
        sessions: Message = {"resume": {}} if self.script.get("resumes") else {}
        capabilities: Message = {"loadSession": bool(self.script.get("loads")), "sessionCapabilities": sessions}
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
        params = cast("Mapping[str, list[Mapping[str, str]]]", message["params"])
        self.servers = [server["name"] for server in params.get("mcpServers", [])]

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
                self._reload(message, replayed=False)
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
