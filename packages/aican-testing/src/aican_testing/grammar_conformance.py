from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_grammar.ports import GrammarAdapter
from aican_grammar.vocabulary import Intent, Named, Vocabulary

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section

BRICK: Final = "grammar"
VOCABULARY: Final = Vocabulary(
    language="en",
    sentences={"stop": ("stop {name}", "stop [the] {channel}"), "speak_louder": ("speak louder",)},
    domains={"stop": "media_player"},
    names=(Named(alias="Player", domains=("media_player",)),),
    channels={"alarm": ("alarm",)},
)
EXPECTED: Final = Intent(name="stop", tool="Player", channel=None, slots=())
ON_A_CHANNEL: Final = Intent(name="stop", tool=None, channel="alarm", slots=())
OF_NO_DOMAIN: Final = Intent(name="speak_louder", tool=None, channel=None, slots=())
SPELLED_OUT: Final = ("stop Player", "stop the alarm", "stop alarm", "speak louder")


async def heard(adapter: GrammarAdapter, section: Section, text: str) -> Intent | None:
    async with adapter.opened(section, context(BRICK, section)) as grammar:
        return grammar.built(VOCABULARY)(text)


async def spelled_out(adapter: GrammarAdapter, section: Section) -> tuple[str, ...]:
    async with adapter.opened(section, context(BRICK, section)) as grammar:
        return grammar.built(VOCABULARY).sentences


def missing(sentences: tuple[str, ...]) -> list[str]:
    return [f"{sentence} is not among the sentences" for sentence in SPELLED_OUT if sentence not in sentences]


def unlike(found: Intent | None, expected: Intent | None) -> list[str]:
    return [] if found == expected else [f"{found} was heard, not {expected}"]


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, GrammarAdapter) else ["the adapter does not fill the port"]


class GrammarConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, grammar_adapter: GrammarAdapter) -> None:
        nothing_wrong(unfilled(grammar_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, grammar_adapter: GrammarAdapter) -> None:
        nothing_wrong(undescribed(grammar_adapter))

    def test_the_settings_given_raise_no_problem(
        self, grammar_adapter: GrammarAdapter, grammar_section: Section
    ) -> None:
        nothing_wrong(problems(grammar_adapter, grammar_section))

    async def test_a_sentence_of_the_vocabulary_is_heard_with_its_tool(
        self, grammar_adapter: GrammarAdapter, grammar_section: Section
    ) -> None:
        nothing_wrong(unlike(await heard(grammar_adapter, grammar_section, "stop Player"), EXPECTED))

    async def test_a_sentence_of_the_vocabulary_is_heard_with_its_channel(
        self, grammar_adapter: GrammarAdapter, grammar_section: Section
    ) -> None:
        nothing_wrong(unlike(await heard(grammar_adapter, grammar_section, "stop the alarm"), ON_A_CHANNEL))

    async def test_words_that_are_no_order_are_not_heard(
        self, grammar_adapter: GrammarAdapter, grammar_section: Section
    ) -> None:
        nothing_wrong(unlike(await heard(grammar_adapter, grammar_section, "tell me a story"), None))

    async def test_a_sentence_of_an_intent_of_no_domain_is_heard_without_a_tool(
        self, grammar_adapter: GrammarAdapter, grammar_section: Section
    ) -> None:
        nothing_wrong(unlike(await heard(grammar_adapter, grammar_section, "speak louder"), OF_NO_DOMAIN))

    async def test_the_sentences_of_the_vocabulary_are_spelled_out(
        self, grammar_adapter: GrammarAdapter, grammar_section: Section
    ) -> None:
        nothing_wrong(missing(await spelled_out(grammar_adapter, grammar_section)))
