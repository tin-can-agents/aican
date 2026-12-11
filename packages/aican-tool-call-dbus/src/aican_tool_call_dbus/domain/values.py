import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

INTEGERS: Final = {
    "y": (0, 2**8 - 1),
    "n": (-(2**15), 2**15 - 1),
    "q": (0, 2**16 - 1),
    "i": (-(2**31), 2**31 - 1),
    "u": (0, 2**32 - 1),
    "x": (-(2**63), 2**63 - 1),
    "t": (0, 2**64 - 1),
}
DOUBLE: Final = "d"
ENTRY: Final = "{"
TEXTS: Final = frozenset("sog")
OBJECT_PATH: Final = re.compile(r"/|(/[A-Za-z0-9_]+)+")


type Json = bool | float | str | list[Json] | dict[str, Json] | None


class Kind(Protocol):
    @property
    def token(self) -> str: ...
    @property
    def signature(self) -> str: ...
    @property
    def children(self) -> Sequence[Kind]: ...


class Reading(Protocol):
    def integer(self, text: str, /) -> int | None: ...
    def double(self, text: str, /) -> float | None: ...
    def is_signature(self, text: str, /) -> bool: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Boxed:
    signature: str
    value: bool | float | str


@dataclass(frozen=True, slots=True, kw_only=True)
class Carried[V]:
    value: V


@dataclass(frozen=True, slots=True, kw_only=True)
class NotCarried:
    value: object
    signature: str


type Conversion[V] = Carried[V] | NotCarried
type Converter = Callable[[Reading, Kind, Json], Conversion[object]]


def reason_of(refused: NotCarried) -> str:
    return f"{refused.value!r} cannot be passed as the D-Bus type {refused.signature}"


def together[V](conversions: Iterable[Conversion[V]]) -> list[V] | NotCarried:
    every = tuple(conversions)
    refused = next((each for each in every if isinstance(each, NotCarried)), None)
    return [each.value for each in every if not isinstance(each, NotCarried)] if refused is None else refused


def _refused(kind: Kind, value: Json) -> NotCarried:
    return NotCarried(value=value, signature=kind.signature)


def _variant(_reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    match value:
        case bool():
            return Carried(value=Boxed(signature="b", value=value))
        case int():
            return Carried(value=Boxed(signature="x", value=value))
        case float():
            return Carried(value=Boxed(signature="d", value=value))
        case str():
            return Carried(value=Boxed(signature="s", value=value))
        case _:
            return _refused(kind, value)


def _boolean(_reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    return Carried(value=value) if isinstance(value, bool) else _refused(kind, value)


def _integer(_reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    lowest, highest = INTEGERS[kind.token]
    if isinstance(value, bool) or not isinstance(value, int) or not lowest <= value <= highest:
        return _refused(kind, value)
    return Carried(value=value)


def _double(_reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return _refused(kind, value)
    return Carried(value=float(value))


def _valid(reading: Reading, token: str, text: str) -> bool:
    if "\0" in text:
        return False
    match token:
        case "o":
            return OBJECT_PATH.fullmatch(text) is not None
        case "g":
            return reading.is_signature(text)
        case _:
            return True


def _text(reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    if not isinstance(value, str) or not _valid(reading, kind.token, value):
        return _refused(kind, value)
    return Carried(value=value)


def _read(reading: Reading, token: str, text: str) -> float | str | None:
    if token in INTEGERS:
        return reading.integer(text)
    return reading.double(text) if token == DOUBLE else text


def _key(reading: Reading, kind: Kind, text: str) -> Conversion[object]:
    key = _read(reading, kind.token, text)
    return _refused(kind, text) if key is None else carried(reading, kind, key)


def _entry(key: Conversion[object], entry: Conversion[object]) -> Conversion[tuple[object, object]]:
    if isinstance(key, NotCarried):
        return key
    return entry if isinstance(entry, NotCarried) else Carried(value=(key.value, entry.value))


def _entries(reading: Reading, kind: Kind, entries: dict[str, Json]) -> Conversion[object]:
    key, entry = kind.children
    converted = together(
        _entry(_key(reading, key, name), carried(reading, entry, value)) for name, value in entries.items()
    )
    return converted if isinstance(converted, NotCarried) else Carried(value=dict(converted))


def _items(conversions: Iterable[Conversion[object]]) -> Conversion[object]:
    converted = together(conversions)
    return converted if isinstance(converted, NotCarried) else Carried(value=converted)


def _array(reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    (item,) = kind.children
    if item.token == ENTRY and isinstance(value, dict):
        return _entries(reading, item, value)
    if item.token != ENTRY and isinstance(value, list):
        return _items(carried(reading, item, each) for each in value)
    return _refused(kind, value)


def _structure(reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    if not isinstance(value, list) or len(value) != len(kind.children):
        return _refused(kind, value)
    return _items(carried(reading, member, value[index]) for index, member in enumerate(kind.children))


CONVERTERS: Final[dict[str, Converter]] = {
    "v": _variant,
    "b": _boolean,
    **dict.fromkeys(INTEGERS, _integer),
    DOUBLE: _double,
    **dict.fromkeys(TEXTS, _text),
    "a": _array,
    "(": _structure,
}


def _uncarried(_reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    return _refused(kind, value)


def carried(reading: Reading, kind: Kind, value: Json) -> Conversion[object]:
    return CONVERTERS.get(kind.token, _uncarried)(reading, kind, value)
