import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

KEPT_ENVIRONMENT: Final = (
    "HOME",
    "PATH",
    "USER",
    "LOGNAME",
    "LANG",
    "LC_ALL",
    "XDG_CONFIG_HOME",
    "XDG_RUNTIME_DIR",
    "CLAUDE_CONFIG_DIR",
)
SETTINGS: Final = json.dumps({"disableAllHooks": True, "alwaysThinkingEnabled": False})
SUBSCRIPTION: Final = "none"


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeCodeSetup:
    executable: str
    model: str
    effort: str
    prompt: str
    warm_up: str
    turns: int
    timeout: float
    warm_up_timeout: float
    retry: float
    grace: float


def environment_of(environ: Mapping[str, str]) -> dict[str, str]:
    return {key: environ[key] for key in KEPT_ENVIRONMENT if key in environ}


def claude_code_argv(setup: ClaudeCodeSetup) -> list[str]:
    return [
        setup.executable,
        "--print",
        "--model",
        setup.model,
        "--effort",
        setup.effort,
        "--system-prompt",
        setup.prompt,
        "--tools",
        "",
        "--setting-sources",
        "project",
        "--settings",
        SETTINGS,
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
    ]


def message(words: str) -> bytes:
    return (json.dumps({"type": "user", "message": {"role": "user", "content": words}}) + "\n").encode()


def paid_by_subscription(init: Mapping[str, object]) -> bool:
    return init.get("apiKeySource") == SUBSCRIPTION


def phrase_of(result: Mapping[str, object]) -> str | None:
    text = result.get("result")
    return text if result.get("is_error") is False and isinstance(text, str) else None
