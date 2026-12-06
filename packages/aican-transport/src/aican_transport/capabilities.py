from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Capabilities:
    cancels_echo: bool = False
    exact_timing: bool = False
    several_speakers: bool = False
    overlaps: bool = False
