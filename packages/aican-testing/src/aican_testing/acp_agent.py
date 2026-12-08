import json
import sys
from collections import deque
from dataclasses import dataclass, field
from typing import IO, TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

SESSION_ID: Final = "scripted"
METHOD_NOT_FOUND: Final = -32601
INTERNAL_ERROR: Final = -32603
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

    def update(self, update: Message) -> None:
        self.send({"method": "session/update", "params": {"sessionId": SESSION_ID, "update": update}})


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
        return None

    def _turn(self, message: Message) -> int | None:
        if self.script.get("refuses"):
            self.wire.send(_error(message, INTERNAL_ERROR, "the prompt is refused"))
            return None
        for step in cast("Sequence[Mapping[str, object]]", self.script.get("turn", [])):
            status = self._step(step, message)
            if status is not None:
                return status
        self.wire.send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return None

    def _new_session(self, message: Message) -> None:
        params = cast("Mapping[str, list[Mapping[str, str]]]", message["params"])
        self.servers = [server["name"] for server in params.get("mcpServers", [])]
        self.wire.send({"id": message["id"], "result": {"sessionId": SESSION_ID}})

    def answer(self, message: Message) -> int | None:
        match message.get("method"):
            case "initialize":
                protocol = self.script.get("protocol", 1)
                result: Message = {"protocolVersion": protocol, "agentCapabilities": {}, "authMethods": []}
                self.wire.send({"id": message["id"], "result": result})
            case "session/new":
                self._new_session(message)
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
