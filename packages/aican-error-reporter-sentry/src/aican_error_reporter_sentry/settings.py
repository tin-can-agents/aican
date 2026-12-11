from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

DSN: Final = "SENTRY_DSN"

SCHEMA: Final[Mapping[str, object]] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "sentry",
    "description": "Sentry has no setting here: its SDK reads the `SENTRY_*` variables of the environment.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
