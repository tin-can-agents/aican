from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

type Action = Mapping[str, object]

PULSE_SINK: Final = "PULSE_SINK"


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    action: Action
    parameters: Mapping[str, object]
    arguments: Mapping[str, object]
    instance: str | None


def environment_for(sink: str | None) -> dict[str, str]:
    return {} if sink is None else {PULSE_SINK: sink}
