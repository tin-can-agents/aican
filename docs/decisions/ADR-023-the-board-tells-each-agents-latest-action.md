# ADR-023 — The board tells each agent's latest action

**Date**: 2026-11-15, amended 2026-12-10
**Status**: accepted, extends [ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md) and [ADR-020](ADR-020-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)

## Context

The board of agents ([ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)) tells which agents work, since when and on what task, but not what each one is doing now. Asked how a task goes, the agent can only say that it runs, when the person wants to hear « it has been waiting for the CI for two minutes ».

An agent reached over ACP announces each subagent as a child session and sends the child's own tool calls on it, each with a title the agent writes and no time of the call.

## Decision

- **A tool call of a subagent becomes an action.** The assistant's adapter tells the port a `ToolCallUpdate` with the agent's id, the title of the call and the moment the bridge heard it. A tool call of the main agent is no action.
- **The board keeps the latest action of each agent**, ordered by that moment, and the `board` tool returns it.

## Consequences

- The agent can answer « what is it doing? » with the latest action and how long ago it happened.
- The action is the call about to run: a command that runs for minutes, such as watching the CI, stays the latest action until the agent's next call, which is what the person wants to hear.
- The action is the agent's own title: an agent that titles a shell call with its command, as `claude-agent-acp` does, puts the command on the board, where the bridge keeps it, logs it and the agent may read it back aloud.

## Alternatives considered

- **The end of a call instead of its start**: a long command, the case that matters, would show the previous action for its whole run.
- **Read each agent's transcript to find its latest action**: the transcripts are an agent's internal format, and reading them on every board read would cost more than one message per call.
