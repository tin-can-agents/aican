from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.configuration.settings import Settings


def run_attributes(
    settings: Settings,
    *,
    hearing: Mapping[str, str | float | bool],
    speech: Mapping[str, str],
    assistant: Mapping[str, str],
) -> dict[str, str | float | bool]:
    end_of_turn = settings.end_of_turn
    return {
        "aican.language": settings.language,
        "aican.hearing.silence": end_of_turn.silence,
        "aican.hearing.settle": end_of_turn.settle,
        **hearing,
        **speech,
        "aican.speech.speed": settings.post_processing.speed,
        **assistant,
    }
