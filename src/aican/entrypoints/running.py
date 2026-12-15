from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aican.configuration.settings import Settings
    from aican.entrypoints.side_channels import RunTold


@dataclass(slots=True, kw_only=True)
class Running:
    settings: Settings
    told: RunTold
    unanswered_after: float
    voice_ready: bool = False
    said_to_start: bool = False
    listening_paused: bool = False
    awaiting_yes: bool = False

    def writes_words(self) -> bool:
        return not self.listening_paused

    @property
    def takes_words(self) -> bool:
        return self.voice_ready and not self.listening_paused
