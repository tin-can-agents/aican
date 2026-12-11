import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, TypeGuard

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_agent_output.ports import Conversation

NOT_JSON: Final = -32700
INVALID_REQUEST: Final = -32600
METHOD_NOT_FOUND: Final = -32601
INVALID_PARAMS: Final = -32602
RESOURCE_NOT_FOUND: Final = -32002

type Id = str | int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Listed:
    id: Id
    directory: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    id: Id
    conversation: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    id: Id
    code: int
    message: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Ignored:
    pass


type Request = Listed | Loaded | Refused | Ignored


def _id(value: object) -> Id:
    return value if isinstance(value, str | int) and not isinstance(value, bool) else None


def _asked(id_: Id, request: object) -> Request:
    match request:
        case {"method": "session/list", "params": {"cursor": str()}}:
            return Refused(id=id_, code=INVALID_PARAMS, message="the sessions are listed at once, without a cursor")
        case {"method": "session/list", "params": {"cwd": str() as directory}}:
            return Listed(id=id_, directory=directory)
        case {"method": "session/list"}:
            return Listed(id=id_, directory=None)
        case {"method": "session/load", "params": {"sessionId": str() as conversation}}:
            return Loaded(id=id_, conversation=conversation)
        case {"method": "session/load"}:
            return Refused(id=id_, code=INVALID_PARAMS, message="session/load needs a sessionId")
        case _:
            return Refused(id=id_, code=METHOD_NOT_FOUND, message="only session/list and session/load are answered")


def _is_table(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, dict)


def request_of(message: object) -> Request:
    if not _is_table(message):
        return Refused(id=None, code=INVALID_REQUEST, message="a request is a JSON object")
    return _asked(_id(message["id"]), message) if "id" in message else Ignored()


def _line(message: Mapping[str, object]) -> str:
    return json.dumps({"jsonrpc": "2.0", **message})


def _is_listed(directory: str | None, wanted: str | None) -> bool:
    return directory is not None and directory.startswith("/") and wanted in {None, directory}


def listing(request: Listed, conversations: tuple[Conversation, ...]) -> str:
    sessions = [
        {"sessionId": each.name, "cwd": each.directory, "updatedAt": each.updated_at.isoformat()}
        for each in conversations
        if _is_listed(each.directory, request.directory)
    ]
    return _line({"id": request.id, "result": {"sessions": sessions}})


def loaded(id_: Id) -> str:
    return _line({"id": id_, "result": {}})


def refusal(refused: Refused) -> str:
    return _line({"id": refused.id, "error": {"code": refused.code, "message": refused.message}})


def unknown(request: Loaded) -> Refused:
    return Refused(id=request.id, code=RESOURCE_NOT_FOUND, message="no such session in the history")


def unreadable() -> Refused:
    return Refused(id=None, code=NOT_JSON, message="a request is one JSON object on one line")
