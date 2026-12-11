# ADR-073 — A command of the main agent holds the conversation a few seconds at most

**Date**: 2026-12-10, amended 2026-12-11
**Status**: accepted

## Context

In a voice session the agent must never block the conversation: while its main agent runs a command in the foreground, it says nothing and hears nothing new, and the speaker waits in silence or under the hold music. The voice instructions ask it to hand every task that is not instant to a background agent, but an instruction is what the agent fails to follow, as for the `working` flag of [ADR-014](ADR-014-the-assistant-tells-when-it-works.md). ACP has no hook through which the bridge could refuse a tool; it only asks the client's permission, with `session/request_permission`, for the calls the agent decides to ask about.

`claude-agent-acp` 0.115.1, read from its published package, sends a client without the AIR capability, such as the bridge, the whole input of the tool in the `rawInput` of the permission request's tool call, of kind `execute` for a shell command. For Claude Code's `Bash`, that input holds `command`, an optional `timeout` in milliseconds and an optional `run_in_background`, as the Claude Agent SDK's `BashInput` declares them. The request comes on the session of the agent that makes the call: the root session for the main agent, the child session of a subagent the agent announced. ACP's answer to a permission request carries only the option chosen: `claude-agent-acp` tells Claude Code a rejection as « User refused permission to run tool », with no reason the client could add.

## Decision

- **The ACP adapter refuses a command that would hold the conversation.** A permission request of kind `execute` on the root session, whose `run_in_background` is not true and whose `timeout` is missing or above the setting `foreground_limit`, is rejected, whether its command is accepted or not; an unaccepted command is refused aloud first, as [ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md) says, since handing it out would not make it run. A subagent's command, a command in the background and every other tool are not limited. A limit of 0 limits nothing. The rule is a pure function of the adapter's domain.
- **The agent is told why, once per turn.** The first rejection of a prompt turn has the adapter send the agent one more prompt, `Words.foreground` of the core's language packs with the limit in seconds, asking it to run the command in the background or hand it to a background agent and to end its turn; the turn lasts until that prompt is answered. The speaker hears nothing of it.
- **The limit lives in the bridge's settings**, in `[assistant.acp]`, and nowhere in the agent's own settings or environment.

## Consequences

- The agent can no longer run a long command in the foreground through a permission it asks: it gets the refusal, then the sentence, and must delegate.
- Only the commands whose permission the agent asks reach the bridge: a command the agent's own settings allow without asking, or a permission mode that asks nothing, escapes the limit.
- The limit relies on fields of `claude-agent-acp`'s tool input, not on ACP: an agent that names its timeout or its background flag otherwise, or sends no `rawInput`, has every foreground command refused, and a release of `claude-agent-acp` that renames them changes the rule silently.
- The sentence arrives as a prompt queued behind the running turn, so the agent reads it once that turn's work stops; the hold music lasts until it is answered.
- Before the agent has spoken after the user's words, the refusal of [ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md) comes first: every command is rejected in silence, and the agent is told to speak first rather than to hand the command out.
- A command declared short that runs longer still holds the conversation until its own timeout ends it.

## Alternatives considered

- **Cancelling a shell tool call that stays in progress longer than the limit**, from the tool call updates: it would catch commands that ask no permission, but `session/cancel` ends the whole turn, not one call, and the work already done would be lost.
- **The reason in the permission answer**: ACP gives the answer no message, and `claude-agent-acp` writes its own.
- **A hook or a variable in the agent's own settings**: it ties the rule to one agent and to files the bridge does not own.
- **Limiting subagents too**: they exist to run long work away from the conversation.
