from typing import TYPE_CHECKING, Final

from aican_grammar.vocabulary import Intent

if TYPE_CHECKING:
    from collections.abc import Mapping

NAME: Final = "name"
CHANNEL: Final = "channel"


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def heard_intent(name: str, values: Mapping[str, object]) -> Intent:
    return Intent(
        name=name,
        tool=_text(values.get(NAME)),
        channel=_text(values.get(CHANNEL)),
        slots=tuple((slot, float(value)) for slot, value in values.items() if isinstance(value, int | float)),
    )
