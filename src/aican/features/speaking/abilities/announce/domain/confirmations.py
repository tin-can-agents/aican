from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class Confirmation:
    sentence: str
    on_channel: Mapping[str, str]
    at_limit: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Confirmations:
    general: str
    by_order: Mapping[str, Confirmation]


def _confirmation(confirmations: Confirmations, order: str | None) -> Confirmation | None:
    if order is None:
        return None
    return confirmations.by_order.get(order)


def confirmation_for(confirmations: Confirmations, order: str | None, channel: str | None, *, at_limit: bool) -> str:
    confirmation = _confirmation(confirmations, order)
    if confirmation is None:
        return confirmations.general
    if at_limit:
        return confirmation.at_limit or confirmations.general
    if channel is None:
        return confirmation.sentence
    return confirmation.on_channel.get(channel, confirmation.sentence)


def every_confirmation(confirmations: Confirmations) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            [
                confirmations.general,
                *(
                    sentence
                    for confirmation in confirmations.by_order.values()
                    for sentence in (
                        confirmation.sentence,
                        *confirmation.on_channel.values(),
                        *((confirmation.at_limit,) if confirmation.at_limit else ()),
                    )
                ),
            ]
        )
    )
