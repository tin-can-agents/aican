import json
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Final, TypeGuard

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

AT: Final = "aican/at"
DIRECTORY: Final = "aican/cwd"


@dataclass(frozen=True, slots=True, kw_only=True)
class Message:
    conversation: str
    directory: str
    at: datetime
    params: Mapping[str, object]


def _is_table(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, dict)


def line_of(message: Message) -> str:
    meta = message.params.get("_meta")
    stamped = {**(meta if _is_table(meta) else {}), AT: message.at.isoformat(), DIRECTORY: message.directory}
    notification = {
        "jsonrpc": "2.0",
        "method": "session/update",
        "params": {**message.params, "_meta": stamped},
    }
    return (
        json.dumps(
            notification,
            ensure_ascii=False,  # pragma: no mutate
        )
        .encode(errors="replace")
        .decode()
    )


def oldest_kept(now: datetime, days: int) -> datetime:
    return now - timedelta(days=days)
