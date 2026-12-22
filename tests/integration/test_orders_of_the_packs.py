from typing import Final

import pytest
from aican_grammar.discovery import grammar_adapter
from aican_grammar.ports import GrammarAdapter
from aican_grammar.vocabulary import Intent, Named, Vocabulary
from aican_testing.conformance import context

from aican.configuration.language import language_pack
from aican.configuration.settings import GrammarSettings, Language, ToolCallsSettings
from aican.entrypoints.control.orders import standards_of
from aican.entrypoints.control.tool_calls import tool_calls_of
from aican.features.control.abilities.recognize_orders.domain.approximation import closest
from aican.features.control.abilities.recognize_orders.domain.standards import standard_domains

pytestmark = pytest.mark.anyio

STANDARDS: Final = standards_of(tool_calls_of(ToolCallsSettings()).values())
NAMED: Final = (Named(alias="Player", domains=("media_player",)), Named(alias="Timer", domains=()))


def hassil() -> GrammarAdapter:
    found = grammar_adapter("hassil")
    assert isinstance(found, GrammarAdapter)
    return found


async def heard(language: Language, names: tuple[Named, ...], text: str) -> Intent | None:
    pack = language_pack(language)
    vocabulary = Vocabulary(
        language=language,
        sentences=pack.orders,
        domains=standard_domains(STANDARDS),
        names=names,
        channels=pack.channels,
    )
    async with hassil().opened({}, context("grammar", {})) as grammar:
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
    assert await heard(language, NAMED, text) == Intent(channel=None, name=intent, tool="Player", slots=())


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
    assert await heard("fr", FRENCH_DEVICES, text) == Intent(channel=None, name=intent, tool=tool, slots=())


ON_A_CHANNEL: Final[tuple[tuple[Language, str, str, str], ...]] = (
    ("fr", "pause la musique", "HassMediaPause", "programs"),
    ("fr", "mets la musique en pause", "HassMediaPause", "programs"),
    ("fr", "reprends la musique", "HassMediaUnpause", "programs"),
    ("fr", "arrête l'alarme", "stop", "alarm"),
    ("fr", "arrête la notification", "stop", "notification"),
    ("en", "pause the music", "HassMediaPause", "programs"),
    ("en", "stop the alarm", "stop", "alarm"),
    ("de", "stoppe den Wecker", "stop", "alarm"),
    ("es", "para la alarma", "stop", "alarm"),
    ("it", "ferma la sveglia", "stop", "alarm"),
    ("nl", "stop de wekker", "stop", "alarm"),
    ("pt", "pare o alarme", "stop", "alarm"),
    ("ar", "أوقف المنبه", "stop", "alarm"),
    ("hi", "अलार्म रोको", "stop", "alarm"),
)


@pytest.mark.parametrize(("language", "text", "intent", "channel"), ON_A_CHANNEL)
async def test_an_order_of_every_language_pack_may_name_a_channel(
    language: Language, text: str, intent: str, channel: str
) -> None:
    assert await heard(language, NAMED, text) == Intent(name=intent, tool=None, channel=channel, slots=())


OF_LEVEL: Final[tuple[tuple[Language, str, str], ...]] = (
    ("fr", "Parle plus fort.", "speak_louder"),
    ("fr", "Parle moins fort.", "speak_softer"),
    ("en", "Speak louder.", "speak_louder"),
    ("en", "Speak softer.", "speak_softer"),
    ("de", "Sprich lauter.", "speak_louder"),
    ("de", "Sprich leiser.", "speak_softer"),
    ("es", "Habla más alto.", "speak_louder"),
    ("es", "Habla más bajo.", "speak_softer"),
    ("it", "Parla più forte.", "speak_louder"),
    ("it", "Parla più piano.", "speak_softer"),
    ("nl", "Praat harder.", "speak_louder"),
    ("nl", "Praat zachter.", "speak_softer"),
    ("pt", "Fala mais alto.", "speak_louder"),
    ("pt", "Fala mais baixo.", "speak_softer"),
    ("ar", "تكلم بصوت أعلى", "speak_louder"),
    ("ar", "تكلم بصوت أخفض", "speak_softer"),
    ("hi", "ज़ोर से बोलो", "speak_louder"),
    ("hi", "धीरे बोलो", "speak_softer"),
)


@pytest.mark.parametrize(("language", "text", "intent"), OF_LEVEL)
async def test_every_language_pack_asks_the_bridge_to_speak_louder_or_softer_without_a_tool(
    language: Language, text: str, intent: str
) -> None:
    assert await heard(language, (), text) == Intent(name=intent, tool=None, channel=None, slots=())


@pytest.mark.parametrize("language", ["fr", "en"])
async def test_turning_the_volume_up_is_no_order_to_the_voice(language: Language) -> None:
    said = {"fr": "monte le volume", "en": "turn the volume up"}[language]
    assert await heard(language, NAMED, said) is None


TO_RESUME: Final[tuple[tuple[Language, str], ...]] = (
    ("fr", "Reprenons la discussion."),
    ("fr", "On reprend la discussion."),
    ("fr", "Reprends la discussion."),
    ("fr", "Reprends la conversation."),
    ("fr", "On peut reprendre la conversation ?"),
    ("en", "Let's resume the conversation."),
    ("en", "Resume the conversation."),
    ("en", "Let's get back to our discussion."),
    ("de", "Lass uns das Gespräch fortsetzen."),
    ("de", "Setzen wir die Unterhaltung fort."),
    ("de", "Machen wir mit dem Gespräch weiter."),
    ("es", "Retomemos la conversación."),
    ("es", "Sigamos la conversación."),
    ("es", "Vamos a retomar la charla."),
    ("it", "Riprendiamo la conversazione."),
    ("it", "Riprendi il discorso."),
    ("it", "Torniamo alla discussione."),
    ("nl", "Laten we het gesprek hervatten."),
    ("nl", "Hervat het gesprek."),
    ("nl", "We gaan verder met het gesprek."),
    ("pt", "Vamos retomar a conversa."),
    ("pt", "Retoma a conversa."),
    ("pt", "Podemos continuar a conversa."),
    ("ar", "لنستأنف المحادثة"),
    ("ar", "دعنا نكمل الحديث"),
    ("hi", "बातचीत फिर से शुरू करो"),
    ("hi", "चलो बातचीत जारी रखते हैं"),
)


@pytest.mark.parametrize(("language", "text"), TO_RESUME)
async def test_every_language_pack_asks_the_bridge_to_resume_the_conversation_without_a_tool(
    language: Language, text: str
) -> None:
    assert await heard(language, NAMED, text) == Intent(name="resume", tool=None, channel=None, slots=())


async def closest_order(language: Language, text: str) -> Intent | None:
    pack = language_pack(language)
    vocabulary = Vocabulary(
        language=language,
        sentences=pack.orders,
        domains=standard_domains(STANDARDS),
        names=NAMED,
        channels=pack.channels,
    )
    async with hassil().opened({}, context("grammar", {})) as grammar:
        recognize = grammar.built(vocabulary)
        close = closest(text, recognize.sentences, GrammarSettings().closeness)
        return None if close is None else recognize(close.sentence)


async def test_a_french_order_misheard_with_words_that_sound_alike_is_close_to_its_sentence() -> None:
    assert await closest_order("fr", "mais la musique en pose.") == Intent(
        name="HassMediaPause", tool=None, channel="programs", slots=()
    )


async def test_a_french_sentence_of_conversation_is_close_to_no_order() -> None:
    assert await closest_order("fr", "Pas de musique.") is None
