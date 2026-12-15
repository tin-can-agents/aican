from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Relaunch:
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class GiveUp:
    deaths: int


type AfterADeath = Relaunch | GiveUp


def after_a_death(deaths: int, *, relaunches: int, pause: float) -> AfterADeath:
    if deaths > relaunches:
        return GiveUp(deaths=deaths)
    return Relaunch(after=pause)
