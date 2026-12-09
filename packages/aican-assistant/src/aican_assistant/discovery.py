from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_assistant.ports import AssistantAdapter

GROUP: Final = "aican.assistants"


def assistant_adapter(name: str, /) -> AssistantAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, AssistantAdapter)


def assistant_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
