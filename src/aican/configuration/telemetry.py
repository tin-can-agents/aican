from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.configuration.settings import Settings


def run_attributes(
    settings: Settings, *, hearing: Mapping[str, str | float | bool], speech: Mapping[str, str]
) -> dict[str, str | float | bool]:
    end_of_turn = settings.end_of_turn
    claude_code = settings.assistant.claude_code
    return {
        "aican.language": settings.language,
        "aican.hearing.silence": end_of_turn.silence,
        "aican.hearing.settle": end_of_turn.settle,
        **hearing,
        **speech,
        "aican.speech.speed": settings.post_processing.speed,
        "aican.claude.model": claude_code.model or "default",
        "aican.claude.subagent_model": claude_code.subagent_model or "default",
    }
