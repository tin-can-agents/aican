from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "opentelemetry"
ATTRIBUTES: Final = "attributes"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "telemetry",
    "description": (
        "What records the traces, metrics and events. The settings of one adapter live in the table named after "
        "it, such as [telemetry.opentelemetry], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the telemetry adapter, as its package registers it in the entry point group "
                "aican.telemetry_sinks. Changing it, or its table, opens a new telemetry before the old one closes."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
