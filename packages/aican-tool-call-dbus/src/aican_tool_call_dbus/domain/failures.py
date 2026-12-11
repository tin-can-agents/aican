from typing import Final

NOT_RUNNING: Final = frozenset(
    {"org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner"}
)


def reason_of(error: str, text: str) -> str:
    return "the application is not running: launch it first" if error in NOT_RUNNING else f"{error}: {text}"
