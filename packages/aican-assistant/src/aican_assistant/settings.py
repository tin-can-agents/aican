from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "acp"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "assistant",
    "description": (
        "The assistant the bridge talks to. The key below is shared by every adapter; the settings of one adapter "
        "live in the table named after it, such as [assistant.acp], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the assistant adapter, as its package registers it in the entry point group "
                "aican.assistants: `acp`, the default, an agent reached over ACP, or `claude_code`, a Claude Code "
                "session. A change needs a restart."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
