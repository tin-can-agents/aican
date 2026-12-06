from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DSN: Final = "SENTRY_DSN"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "sentry",
    "description": "Sentry has no setting here: its SDK reads the `SENTRY_*` variables of the environment.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
