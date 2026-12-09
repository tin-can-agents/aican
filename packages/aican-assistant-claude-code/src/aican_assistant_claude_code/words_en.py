from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "The tools that still run are reply, TaskStop, ToolSearch to load it, SubagentHandback and the "
    "tools of the user's applications, whose names start with mcp__tool-."
)

SAY_IT: Final = (
    "This turn wrote text without saying it with reply: the user has no screen and did not hear it. "
    "Say it now with reply, written for the ear. "
    "If you chose to stay silent, end the turn without writing anything."
)

SAY_THE_RESULT: Final = (
    "This turn was opened by the end of a background work and said nothing: the user has no screen and is waiting. "
    "If the work is over, whether it succeeded, failed or was stopped, "
    "say its result now with reply, written for the ear. "
    "If it is only an intermediate step, end the turn without writing anything."
)
