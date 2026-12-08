from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True, kw_only=True)
class Capabilities:
    cancels_echo: bool
    exact_timing: bool
    several_speakers: bool
    overlaps: bool


NO_CAPABILITIES: Final = Capabilities(cancels_echo=False, exact_timing=False, several_speakers=False, overlaps=False)
