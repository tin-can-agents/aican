from typing import Final

import pytest
from aican_grammar.discovery import grammar_adapter
from aican_grammar.ports import GrammarAdapter
from aican_grammar.vocabulary import Intent, Named, Vocabulary
from aican_testing.conformance import context

from aican.configuration.language import language_pack
from aican.configuration.settings import Language
from aican.features.control.abilities.recognize_orders.domain.direct_orders import standard_domains

pytestmark = pytest.mark.anyio

NAMED: Final = (Named(alias="Player", domains=("media_player",)), Named(alias="Timer", domains=()))


def hassil() -> GrammarAdapter:
    found = grammar_adapter("hassil")
    assert isinstance(found, GrammarAdapter)
    return found


async def heard(language: Language, names: tuple[Named, ...], text: str) -> Intent | None:
    vocabulary = Vocabulary(
        language=language, sentences=language_pack(language).orders, domains=standard_domains(), names=names
    )
    async with hassil().opened({}, context("grammar")) as grammar:
        return grammar.built(vocabulary)(text)


SAID: Final[tuple[tuple[Language, str, str], ...]] = (
    ("en", "stop Player", "stop"),
    ("en", "quit Player", "quit"),
    ("fr", "Arrête Player.", "stop"),
    ("fr", "Quitte Player.", "quit"),
    ("de", "Stoppe Player.", "stop"),
    ("de", "Beende Player.", "quit"),
    ("es", "Para Player.", "stop"),
    ("es", "Cierra Player.", "quit"),
    ("it", "Ferma Player.", "stop"),
    ("it", "Chiudi Player.", "quit"),
    ("nl", "Stop Player.", "stop"),
    ("nl", "Sluit Player af.", "quit"),
    ("pt", "Pare Player.", "stop"),
    ("pt", "Feche Player.", "quit"),
    ("ar", "أوقف Player", "stop"),
    ("ar", "أغلق Player", "quit"),
    ("hi", "Player रोको", "stop"),
    ("hi", "Player बंद करो", "quit"),
)


@pytest.mark.parametrize(("language", "text", "intent"), SAID)
async def test_the_orders_of_every_language_pack_are_heard(language: Language, text: str, intent: str) -> None:
    assert await heard(language, NAMED, text) == Intent(name=intent, tool="Player", slots=())


FRENCH_DEVICES: Final = (
    Named(alias="lecteur", domains=("media_player",)),
    Named(alias="orgue", domains=("media_player",)),
)
ARTICLES_FR: Final = (
    ("arrête le lecteur", "stop", "lecteur"),
    ("quitte le lecteur", "quit", "lecteur"),
    ("arrête lecteur", "stop", "lecteur"),
    ("quitte lecteur", "quit", "lecteur"),
    ("arrête la lecteur", "stop", "lecteur"),
    ("ferme l'orgue", "quit", "orgue"),
    ("stoppe l'orgue", "stop", "orgue"),
)


@pytest.mark.parametrize(("text", "intent", "tool"), ARTICLES_FR)
async def test_a_french_order_takes_an_optional_article_before_the_name(text: str, intent: str, tool: str) -> None:
    assert await heard("fr", FRENCH_DEVICES, text) == Intent(name=intent, tool=tool, slots=())
