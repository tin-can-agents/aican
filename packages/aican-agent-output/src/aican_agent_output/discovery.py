from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_agent_output.ports import AgentOutputAdapter

GROUP: Final = "aican.agent_outputs"


def agent_output_adapter(name: str, /) -> AgentOutputAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, AgentOutputAdapter)


def agent_output_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
