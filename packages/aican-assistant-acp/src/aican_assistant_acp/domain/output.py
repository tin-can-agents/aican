from typing import TYPE_CHECKING, TypeGuard

if TYPE_CHECKING:
    from collections.abc import Mapping


def _is_table(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _said_by_the_user(params: Mapping[str, object]) -> tuple[Mapping[str, object], ...]:
    blocks = params.get("prompt")
    if not _is_list(blocks):
        return ()
    session = params["sessionId"]
    return tuple(
        {"sessionId": session, "update": {"sessionUpdate": "user_message_chunk", "content": block}} for block in blocks
    )


def updates_of(message: Mapping[str, object], *, sent: bool) -> tuple[Mapping[str, object], ...]:
    params = message.get("params")
    if not _is_table(params) or "sessionId" not in params:
        return ()
    match message.get("method"), sent:
        case "session/update", False:
            return (params,)
        case "session/prompt", True:
            return _said_by_the_user(params)
        case _:
            return ()


def session_of(params: Mapping[str, object]) -> str:
    return str(params["sessionId"])
