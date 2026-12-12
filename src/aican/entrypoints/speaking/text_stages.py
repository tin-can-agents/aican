from functools import partial
from typing import TYPE_CHECKING

from aican.features.speaking.domain.openings import without_opening

if TYPE_CHECKING:
    from aican.configuration.language import LanguagePack
    from aican.features.speaking.domain.text_stages import TextStage


def reply_stages(language: LanguagePack) -> tuple[TextStage, ...]:
    return (partial(without_opening, openings=language.reply_openings, conjunctions=language.reply_conjunctions),)
