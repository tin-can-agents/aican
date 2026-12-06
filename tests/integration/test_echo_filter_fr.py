import pytest
from aican_echo_filter.discovery import echo_filter_adapter
from aican_echo_filter.ports import EchoFilter, EchoFilterAdapter
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus

from aican.features.hearing.domain.noise import normalized

pytestmark = pytest.mark.anyio

HANDED: Section = {"window": 20.0, "fewest_words": 4, "likeness": 0.75}
SAID = (
    "Pour que l'essai ait un sens, le micro du téléphone doit rester ouvert.",
    "J'ai reçu des mots de moi.",
    "Encore l'écho. Remettons le casque.",
    "Le pont m'entend.",
    "J'ai reçu au moins deux de mes phrases comme si elles venaient de toi.",
    "Remets ton casque.",
    "Tu préfères la version courte ou la version longue ?",
    "Continue.",
    "Je regarde dans tes notes.",
)


def rapidfuzz() -> EchoFilterAdapter:
    found = echo_filter_adapter("rapidfuzz")
    assert isinstance(found, EchoFilterAdapter)
    return found


def say_all(echo_filter: EchoFilter) -> None:
    for rank, sentence in enumerate(SAID):
        echo_filter.said(normalized(sentence), float(rank))


async def heard_back(text: str) -> bool:
    context = Context(brick="echo_filter", clock=lambda: float(len(SAID)), publish=Bus(buffer=1).publish)
    async with rapidfuzz().opened(HANDED, context) as echo_filter:
        say_all(echo_filter)
        return echo_filter.echoes(normalized(text))


@pytest.mark.parametrize(
    "text",
    [
        "que l'essai est un sens le milieu.",
        "J'ai reçu les mots de moi.",
        "Encore l'écho. Remettons...",
        "Le pont m'entend. J'ai reçu au moins deux de mes phrases comme si elles venaient de toi. Remets ton casse.",
        "Continue.",
    ],
)
async def test_the_echoes_heard_in_the_trial_are_recognised(text: str) -> None:
    assert await heard_back(text)


@pytest.mark.parametrize(
    "text",
    [
        "Oui.",
        "La version longue.",
        "Regarde dans mes notes de réunion d'hier.",
        "Non attends, je voulais parler du budget de la maison.",
        "Le pont m'entend. Attends, je voulais parler du budget de la maison.",
    ],
)
async def test_the_speakers_own_words_are_not_taken_for_an_echo(text: str) -> None:
    assert not await heard_back(text)
