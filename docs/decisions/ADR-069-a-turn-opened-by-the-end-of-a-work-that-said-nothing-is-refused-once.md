# ADR-069 — A turn opened by the end of a work that said nothing is refused once

**Date**: 2026-12-09
**Status**: accepted

## Context

[ADR-065](ADR-065-a-turn-that-ends-with-text-claude-did-not-say-is-refused-once.md) refuses once a turn of the main agent that ends with text it did not say, and lets a turn without text end: that is how Claude stays silent on purpose. After a background agent reports back, Claude Code lets the main agent end its turn with nothing at all (#447). The transcripts of a voice session of 2026-12-08 show it: the model answers with an empty thinking block, the `Stop` hooks run and let the turn end, and only then does Claude Code add the text « No response requested. », made by no model. The result of the work is never heard, and the person waits without knowing it is over.

The [hooks reference](https://code.claude.com/docs/en/hooks.md), read on 2026-12-09, and the same transcripts give what tells such a turn apart:

- `UserPromptSubmit` runs on the turns Claude Code opens on its own, with their prompt, as [ADR-014](ADR-014-claude-codes-hooks-tell-when-claude-works.md) already uses.
- The end of a background task opens its turn with a prompt whose line starts with `<task-notification>`, which holds its `<status>`, `completed`, `failed` or `killed`. A subagent's hand-back opens its turn with a prompt whose line starts with `<agent-message ` (« Another Claude session sent a message: » then `<agent-message from="…">`), and the transcripts show `UserPromptSubmit` running on it.
- Nothing in these prompts says whether the work was the whole of what the person asked or a step of it: an agent that only updated an issue, or one of several working towards one answer.

The maintainer decided on 2026-12-09 that the end of a work, whether it succeeded, failed or was stopped, is always said, and an intermediate step never; that Claude alone judges which it is; and that a mechanism makes it judge, rather than an instruction, which is what fails.

## Decision

- **The spoken hook of ADR-065 also learns how a turn opens.** On `UserPromptSubmit`, which Claude Code waits for, it creates the file `assistant.claude_code.result_flag` when a line of the prompt starts with `<task-notification>` or `<agent-message `, the end of a work, and removes it otherwise.
- **A turn that the end of a work opened and that said nothing is refused once, with or without text.** At `Stop`, when the result flag is there, the turn called neither `reply`, `play` nor `end_session`, and Claude Code does not already continue because of a stop hook, the hook blocks with a reason of its own, in the session's language: say the result with `reply` if the work is over, whether it succeeded, failed or was stopped, and end the turn without writing anything if it is only an intermediate step. The stop that follows always ends, as in ADR-065: Claude has judged, and its silence is then deliberate. `Stop` removes the result flag with the spoken flag.
- **The hooks log at the level of the bridge's log.** The launch hands the assistant the level of the root logger of `[logging]`, the default log's `INFO` without that section and the standard library's `WARNING` when the section sets none, and `aican-claude-settings` passes it to every hook with `--log-level`. The spoken hook logs at `DEBUG` the event it reads and the answer it gives, so that setting the bridge's log to `DEBUG` shows what Claude Code hands it at the end of each turn, with no setting of its own.
- **The hooks start light, straight from the bridge's environment.** Since a hook now runs before every prompt, the three hooks of Claude Code, the spoken, the tool and the activity hook, are handled alike. `aican-claude-settings` writes each command as the console script of the environment that `aican-assistant-launch` runs in, the folder `sysconfig` names `scripts`, which the launch hands the assistant in place of the project, instead of `uv run --project … --frozen`. A hook module imports only the standard library and the package's light modules: it reads Claude Code's JSON with `json`, its values are frozen dataclasses, and the files and the socket it needs are required options; neither pydantic nor platformdirs, which `settings` brings, is loaded, which a test of each hook checks in a fresh interpreter. The activity hook writes its news with `json`, and the bridge reads it back with the same module. argparse stays, until #462 decides whether the hooks go through the bridge.
- **The environment is synchronised when the bridge starts, not at each event.** `scripts/claude-voice.sh` runs its first command, then the bridge itself, through `uv run --frozen`, which synchronises the environment with the lock before Claude Code starts; the hooks run in that environment afterwards as it is. Changing it takes a restart, or later an explicit update command, a possible follow-up of the `aican` command of #400 and #457.

## Consequences

- The result of a background work is heard: a turn that ended in silence is held back once, and Claude says it, or confirms its silence for a step.
- Each end of a work that is a step costs one more model call, the one that confirms the silence. A subagent that hands back opens two turns, the hand-back and the notification that its task ended: the second, when Claude already said the result in the first, is refused once and ends silent.
- Claude still judges what is a step: the mechanism forces the judgement, it does not make it. A result Claude judges a step is not heard.
- Every prompt, typed or spoken, waits for one more hook before Claude Code calls the model. Measured on 2026-12-09 on the maintainer's machine under a load of 10 to 12, 30 runs twice for each hook, the median of a hook went from 180 to 277 ms through `uv run` with pydantic to 57 to 65 ms run straight and light, for each of the three; 15 to 17 ms of it is the interpreter starting, about 15 ms `logging` and 10 ms argparse. The tool hook, which Claude Code waits for before every tool call, gains as much.
- A hook runs the environment as it was when the bridge started: a `git pull` or a changed lock reaches the hooks only at the next start, and a hook whose script is missing from that environment fails until then.
- A notification that Claude Code attaches to a turn already running opens no turn and runs no `UserPromptSubmit`: that turn keeps the rules of the turn it is.
- The markers are Claude Code's wording, not a documented field: a Claude Code that changes them makes the hook let a silent result through again, as before. The `DEBUG` log of the hook shows the prompt it reads: it is the check to repeat after an upgrade, with the reference.
- The `Launch` of the assistant contract carries the level, so every assistant adapter is handed it.

## Alternatives considered

- **A result is final when no agent is left at work**: no judgement of Claude, but the hook would need the board that only the bridge keeps, and a work done in several agents would be said only at its last one, while the bridge already says how many works are left.
- **A tool to call to stay silent**: as firm, but one more tool of the voice server, and it is still Claude that judges; ending without text after a refusal says the same without a new tool.
- **Saying the result with the bridge's voice**: the hook would read the agent's report aloud, written for a screen, and would speak for Claude, as ADR-065 already set aside.
- **Refusing only the notifications whose status is `completed`**: a failed or stopped work is also an end the person waits for.
- **Not waiting for the hook on `UserPromptSubmit`**: no wait before the model call, but the flag could be written after the `Stop` it is meant for.
- **Keeping `uv run` for the hooks**: the environment is checked against the lock at each event, for about 30 ms more each time, while the bridge, which runs from the same environment, is not checked after its start either.
- **Hooks that no longer start a process**, an `http` hook to the bridge or a line written to its socket: about a millisecond, but the state of the turn would move into the bridge, which #462 explores.
- **A level of its own for the hooks' log**: one more setting to keep in step with `[logging]`, for lines that belong to the bridge's log.
