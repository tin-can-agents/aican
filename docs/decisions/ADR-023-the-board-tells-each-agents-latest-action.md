# ADR-023 — The board tells each agent's latest action

**Date**: 2026-11-15
**Status**: accepted, extends [ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md) and [ADR-020](ADR-020-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)

## Context

The board of agents ([ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)) tells which agents work, since when and on what task, but not what each one is doing now. Asked how a task goes, Claude can only say that it runs, when the person wants to hear « it has been waiting for the CI for two minutes ».

The [hooks reference](https://code.claude.com/docs/en/hooks.md), read on 2026-11-15, lists `agent_id` and `agent_type` among the common input fields: `agent_id` identifies the subagent the hook fires in, and `agent_type`, its type, is present when the hook fires inside a subagent. `PreToolUse` adds `tool_name`, `tool_input` and `tool_use_id`, with no time of the call. The reference documents the fields of `tool_input` per tool, a command and its optional description for `Bash`, a path for the file tools, an address for `WebFetch`, among others. A command hook with `"async": true` runs in the background, receives the same input, and cannot block or change the call. [ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md) found in #3 that `agent_id` is absent from the main agent's calls and present on any subagent's, in the foreground or the background.

## Decision

- **The activity hook also runs on `PreToolUse`, in the background.** It sits beside the tool hook in the same matcher. The tool hook stays waited for, since it must answer before the tool runs; the activity hook is async, so an agent never waits on the bridge.
- **A call carrying an `agent_id` becomes an action.** The hook sends the bridge the agent's id, a short action and the moment the hook runs. A call without `agent_id`, the main agent's, sends nothing.
- **The action says what the agent does, never what it handles.** It is drawn from the fields that describe a call, and never carries a command, a whole path or address, nor a file's content.
- **The board keeps the latest action of each agent**, ordered by the moment the hook stamped, and the `board` tool returns it.

## Consequences

- Claude can answer « what is it doing? » with the latest action and how long ago it happened.
- Every tool call of the session, the main agent's included, starts one more `uv run` process, in the background; the main agent's ends without contacting the bridge.
- The moment is taken when the hook starts, after `uv run`'s startup, not when the tool was called; its startup varies by a few hundred milliseconds ([ADR-020](ADR-020-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)). Two calls made within that span, such as parallel calls of one message, may be ordered either way; calls seconds apart, the usual case, are ordered right.
- The action is the call about to run: a command that runs for minutes, such as watching the CI, stays the latest action until the agent's next call, which is what the person wants to hear.
- A session started before this change keeps the hooks it was launched with: the settings come from `aican-claude-settings` at launch, so the launcher must be run again for the actions to reach the board.

## Alternatives considered

- **`PostToolUse` instead of `PreToolUse`**: it fires only once the tool has finished, so a long command, the case that matters, would show the previous action for its whole run.
- **Wait for the hook on `PreToolUse`**: it would keep the order of the actions, but would delay every tool call of every agent by the hook's startup.
- **Stamp the action when the bridge hears it**: the hooks run in the background, and an older action heard later would then replace a later one.
- **Send the command, the path or the address**: more precise, but a command can carry secrets and a path or a query string personal data, which the bridge would keep and log, and Claude would read back aloud.
- **Read each agent's transcript to find its latest action**: the transcripts are Claude Code's internal format, and reading them on every board read would cost more than one message per call.
