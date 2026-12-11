from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

INTEGRATED: Final = "lavfi.r128.I"
GATE: Final = -70.0


def integrated_of(told: Iterable[Mapping[str, str]], integrated: float | None) -> float | None:
    measures = [each[INTEGRATED] for each in told if INTEGRATED in each]
    if not measures:
        return integrated
    measured = float(measures[-1])
    return measured if measured > GATE else None
