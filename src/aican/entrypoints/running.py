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
