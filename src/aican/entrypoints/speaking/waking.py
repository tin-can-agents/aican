import logging
from typing import TYPE_CHECKING

import anyio
from aican_audio.limiting import limiter
from aican_transport.audio import RATE

from aican.entrypoints.speaking.mixing import mix_of
from aican.features.speaking.abilities.announce.implementation.announce import CACHE
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.abilities.mix.implementation.player import Player

if TYPE_CHECKING:
    from aican_speech.ports import Synthesis

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings
    from aican.entrypoints.transport import Exchange

logger = logging.getLogger(__name__)


async def said_to_start(settings: Settings, language: LanguagePack, voice: Synthesis, exchange: Exchange) -> bool:
    pcm = await voice.cache(CACHE).stored(language.voice_starting)
    if pcm is None:
        logger.info("no recorded notice says that the bridge is waking: it is recorded once the voice is ready")
        return False
    player = Player(
        clock=anyio.current_time,
        master=limiter(ceiling=settings.master.ceiling, rate=RATE),
        mix=mix_of(settings, RATE),
    )
    player.play(Kind.VOICE, pcm)
    exchange.outgoing = player
    logger.info("the bridge is waking, said with %r", language.voice_starting)
    return True
