from dataclasses import dataclass
from typing import Final

from aican_tool_call_dbus.domain.values import INTEGERS, Boxed, Carried, Json, NotCarried, carried
from hypothesis import given
from hypothesis import strategies as st


@dataclass(frozen=True, slots=True)
class Kind:
    token: str
    signature: str
    children: tuple[Kind, ...] = ()


@dataclass(frozen=True, slots=True)
class Reading:
    def integer(self, _text: str, /) -> int | None:
        return None

    def double(self, _text: str, /) -> float | None:
        return None

    def is_signature(self, _text: str, /) -> bool:
        return False


READING: Final = Reading()
TEXT: Final = Kind("s", "s")
LIST: Final = Kind("a", "as", (TEXT,))
DICTIONARY: Final = Kind("a", "a{sv}", (Kind("{", "{sv}", (TEXT, Kind("v", "v"))),))
SIGNATURES: Final[dict[type, str]] = {bool: "b", int: "x", float: "d", str: "s"}
CODES: Final = st.sampled_from(sorted(INTEGERS))
TEXTS: Final = st.text(alphabet=st.characters(exclude_characters="\0"))


def boxes(entries: dict[str, Json]) -> dict[str, Boxed]:
    return {key: boxed(value=value) for key, value in entries.items() if isinstance(value, bool | float | int | str)}


def boxed(*, value: bool | float | str) -> Boxed:
    return Boxed(signature=SIGNATURES[type(value)], value=value)


@given(CODES, st.data())
def test_every_integer_within_its_type_is_carried(code: str, data: st.DataObject) -> None:
    lowest, highest = INTEGERS[code]
    value = data.draw(st.integers(min_value=lowest, max_value=highest))
    assert carried(READING, Kind(code, code), value) == Carried(value=value)


@given(CODES, st.integers(min_value=1))
def test_every_integer_beyond_its_type_is_refused(code: str, beyond: int) -> None:
    value = INTEGERS[code][1] + beyond
    assert carried(READING, Kind(code, code), value) == NotCarried(value=value, signature=code)


@given(st.lists(TEXTS))
def test_every_list_of_texts_is_carried_as_it_is(texts: list[Json]) -> None:
    assert carried(READING, LIST, texts) == Carried(value=texts)


@given(st.dictionaries(TEXTS, st.one_of(st.booleans(), st.integers(), st.floats(allow_nan=False), TEXTS)))
def test_every_dictionary_of_variants_is_carried_entry_by_entry(entries: dict[str, Json]) -> None:
    assert carried(READING, DICTIONARY, entries) == Carried(value=boxes(entries))


@given(TEXTS, TEXTS)
def test_no_text_holding_a_nul_is_carried(before: str, after: str) -> None:
    text = f"{before}\0{after}"
    assert carried(READING, TEXT, text) == NotCarried(value=text, signature="s")
