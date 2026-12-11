from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    RESUME,
    Intent,
    NotAnOrder,
    Order,
    Resume,
    recognized,
    words_of,
)
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire, ToolCommands
from tests.features.control.abilities.recognize_orders.domain.test_standards import command

WORDS = st.from_regex(r"[A-Za-z][a-z]{0,8}( [A-Za-z][a-z]{0,8}){0,2}", fullmatch=True)
MEMBERS = st.from_regex(r"[A-Z][a-z]{1,8}([A-Z][a-z]{1,8}){0,2}", fullmatch=True)
PUNCTUATION = st.sampled_from(["", ".", ",", "!", "?", " ..."])


def tool(alias: str, member: str) -> ToolCommands:
    return ToolCommands(
        alias=alias,
        commands=(command(f"org.example.{member}"),),
        auto={f"org.example.{member}": True},
        undo={},
        orders={},
    )


def said(alias: str, member: str, mark: str) -> str:
    return f"{alias}{mark} {member}{mark}"


def command_of(text: str, tools: tuple[ToolCommands, ...]) -> str | None:
    recognition = recognized(text, None, Repertoire(tools=tools, standards=()))
    return recognition.command if isinstance(recognition, Order) else None


@given(st.text())
def test_words_are_found_again_in_words(text: str) -> None:
    assert words_of(words_of(text)) == words_of(text)


@given(WORDS, MEMBERS, PUNCTUATION)
def test_an_alias_then_a_title_however_punctuated_is_an_order(alias: str, member: str, mark: str) -> None:
    assert command_of(said(alias, member, mark), (tool(alias, member),)) == f"org.example.{member}"


@given(WORDS, MEMBERS)
def test_a_title_alone_is_never_an_order(alias: str, member: str) -> None:
    assert recognized(member, None, Repertoire(tools=(tool(alias, member),), standards=())) == NotAnOrder()


@given(st.text(), st.none() | WORDS, st.lists(st.tuples(WORDS, MEMBERS), max_size=3))
def test_an_intent_to_resume_without_a_tool_always_resumes(
    text: str, channel: str | None, tools: list[tuple[str, str]]
) -> None:
    heard = Intent(name=RESUME, tool=None, channel=channel, slots=())
    repertoire = Repertoire(tools=tuple(tool(alias, member) for alias, member in tools), standards=())
    assert isinstance(recognized(text, heard, repertoire), Resume | Order)
