from dataclasses import dataclass
from typing import Final

import pytest
from aican_tool_call_dbus.domain.values import (
    Boxed,
    Carried,
    Conversion,
    Json,
    NotCarried,
    carried,
    reason_of,
    together,
)


@dataclass(frozen=True, slots=True)
class Kind:
    token: str
    signature: str
    children: tuple[Kind, ...] = ()


@dataclass(frozen=True, slots=True)
class Reading:
    numbers: dict[str, int | float]
    signatures: frozenset[str]

    def integer(self, text: str, /) -> int | None:
        number = self.numbers.get(text)
        return number if isinstance(number, int) else None

    def double(self, text: str, /) -> float | None:
        return self.numbers.get(text)

    def is_signature(self, text: str, /) -> bool:
        return text in self.signatures


READING: Final = Reading(numbers={"7": 7, "0.5": 0.5}, signatures=frozenset({"a{sv}"}))


def scalar(code: str) -> Kind:
    return Kind(code, code)


def list_of(item: Kind) -> Kind:
    return Kind("a", f"a{item.signature}", (item,))


def dictionary(key: str, entry: Kind) -> Kind:
    return list_of(Kind("{", f"{{{key}{entry.signature}}}", (scalar(key), entry)))


TEXTS: Final = list_of(scalar("s"))
VARIANTS: Final = dictionary("s", scalar("v"))
NUMBERS: Final = dictionary("i", scalar("x"))
HALVES: Final = dictionary("d", scalar("s"))
PAIR: Final = Kind("(", "(sx)", (scalar("s"), scalar("x")))


def boxed(signature: str, *, value: bool | float | str) -> Boxed:
    return Boxed(signature=signature, value=value)


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        (scalar("b"), True, True),
        (scalar("x"), -5, -5),
        (scalar("y"), 0, 0),
        (scalar("y"), 255, 255),
        (scalar("n"), -(2**15), -(2**15)),
        (scalar("n"), 2**15 - 1, 2**15 - 1),
        (scalar("q"), 0, 0),
        (scalar("q"), 2**16 - 1, 2**16 - 1),
        (scalar("i"), -(2**31), -(2**31)),
        (scalar("i"), 2**31 - 1, 2**31 - 1),
        (scalar("u"), 0, 0),
        (scalar("u"), 2**32 - 1, 2**32 - 1),
        (scalar("x"), -(2**63), -(2**63)),
        (scalar("x"), 2**63 - 1, 2**63 - 1),
        (scalar("t"), 0, 0),
        (scalar("t"), 2**64 - 1, 2**64 - 1),
        (scalar("d"), 1, 1.0),
        (scalar("d"), 0.5, 0.5),
        (scalar("s"), "Playlist", "Playlist"),
        (scalar("s"), "/org/", "/org/"),
        (scalar("o"), "/org/mpris/track/1", "/org/mpris/track/1"),
        (scalar("o"), "/", "/"),
        (scalar("g"), "a{sv}", "a{sv}"),
        (scalar("v"), True, boxed("b", value=True)),
        (scalar("v"), 3, boxed("x", value=3)),
        (scalar("v"), 0.5, boxed("d", value=0.5)),
        (scalar("v"), "on", boxed("s", value="on")),
        (TEXTS, ["a", "b"], ["a", "b"]),
        (VARIANTS, {"rate": 1.5}, {"rate": boxed("d", value=1.5)}),
        (NUMBERS, {"7": 8}, {7: 8}),
        (HALVES, {"0.5": "half"}, {0.5: "half"}),
        (PAIR, ["a", 1], ["a", 1]),
        (list_of(scalar("g")), ["a{sv}"], ["a{sv}"]),
        (dictionary("g", scalar("g")), {"a{sv}": "a{sv}"}, {"a{sv}": "a{sv}"}),
        (Kind("(", "(g)", (scalar("g"),)), ["a{sv}"], ["a{sv}"]),
    ],
)
def test_a_json_value_is_carried_as_the_d_bus_value_of_its_type(kind: Kind, value: Json, expected: object) -> None:
    assert carried(READING, kind, value) == Carried(value=expected)


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        (scalar("b"), 1),
        (scalar("x"), True),
        (scalar("x"), 1.5),
        (scalar("y"), 256),
        (scalar("y"), -1),
        (scalar("n"), 2**15),
        (scalar("n"), -(2**15) - 1),
        (scalar("q"), 2**16),
        (scalar("q"), -1),
        (scalar("i"), 2**31),
        (scalar("i"), -(2**31) - 1),
        (scalar("u"), 2**32),
        (scalar("u"), -1),
        (scalar("x"), 2**63),
        (scalar("x"), -(2**63) - 1),
        (scalar("t"), 2**64),
        (scalar("t"), -1),
        (scalar("d"), True),
        (scalar("d"), "1"),
        (scalar("s"), 1),
        (scalar("v"), None),
        (scalar("v"), [1]),
        (TEXTS, "a"),
        (TEXTS, {"a": "b"}),
        (VARIANTS, ["a"]),
        (PAIR, ["a"]),
        (PAIR, "a1"),
        (scalar("h"), 3),
        (scalar("s"), "a\0b"),
        (scalar("o"), "not a path"),
        (scalar("o"), "/org/"),
        (scalar("g"), "a{"),
    ],
)
def test_a_json_value_of_another_type_is_refused_with_the_type_expected(kind: Kind, value: Json) -> None:
    assert carried(READING, kind, value) == NotCarried(value=value, signature=kind.signature)


@pytest.mark.parametrize(
    ("kind", "value", "refused"),
    [
        (TEXTS, ["a", 1], NotCarried(value=1, signature="s")),
        (PAIR, ["a", "b"], NotCarried(value="b", signature="x")),
        (VARIANTS, {"rate": None}, NotCarried(value=None, signature="v")),
        (NUMBERS, {"seven": 8}, NotCarried(value="seven", signature="i")),
        (NUMBERS, {"seven": "eight"}, NotCarried(value="seven", signature="i")),
        (HALVES, {"half": "half"}, NotCarried(value="half", signature="d")),
    ],
)
def test_what_a_value_holds_is_refused_by_itself(kind: Kind, value: Json, refused: NotCarried) -> None:
    assert carried(READING, kind, value) == refused


def test_a_refusal_says_the_value_and_the_type() -> None:
    assert reason_of(NotCarried(value="5", signature="x")) == "'5' cannot be passed as the D-Bus type x"


@pytest.mark.parametrize(
    ("conversions", "expected"),
    [
        ((), []),
        ((Carried(value=1), Carried(value=2)), [1, 2]),
        (
            (Carried(value=1), NotCarried(value=2, signature="s"), NotCarried(value=3, signature="s")),
            NotCarried(value=2, signature="s"),
        ),
    ],
)
def test_values_are_carried_together_unless_one_is_refused(
    conversions: tuple[Conversion[int], ...], expected: list[int] | NotCarried
) -> None:
    assert together(conversions) == expected
