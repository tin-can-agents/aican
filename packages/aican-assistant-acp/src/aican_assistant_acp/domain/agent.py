from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Agent:
    command: str
    args: tuple[str, ...]
    environment: dict[str, str]
    directory: str
    tool_title: str
    session_file: str
