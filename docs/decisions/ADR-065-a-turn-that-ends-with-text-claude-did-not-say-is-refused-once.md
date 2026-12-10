# ADR-065 — A turn that ends with text Claude did not say is refused once

**Date**: 2026-12-07, amended 2026-12-10
**Status**: accepted

## Context

In a voice session the speaker has no screen: only what Claude sends through `reply`, `play` or the goodbye of `end_session` is heard. Claude sometimes ends a turn with text written in the terminal and none of these calls, most often when a background task reports back and Claude Code starts a turn on its own: Claude writes its summary of the result and stops, and the speaker hears nothing (#395). The instructions already say to answer with `reply`; as for the `working` flag of [ADR-014](ADR-014-claude-codes-hooks-tell-when-claude-works.md) and the delegation of [ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md), relying on Claude to follow them is what fails.

The [hooks reference](https://code.claude.com/docs/en/hooks.md), read on 2026-12-07, gives what is needed:

- `Stop` runs when the main agent has finished responding, never for a subagent, which gets `SubagentStop`. A hook that answers `{"decision": "block", "reason": …}` keeps the turn going, and Claude reads the reason.
- Its input carries `last_assistant_message`, the text of Claude's final response, and `stop_hook_active`, true when Claude Code already continues because of a stop hook; the reference advises checking it so as not to block on a condition that never resolves. Reading the transcript instead is discouraged: it may not hold the final message yet.
- `PostToolUse` runs after a tool call that succeeded, with the tool's name and, for a subagent's call, its `agent_id`, absent from the main agent's.
- `UserPromptSubmit` runs when a turn opens, typed, spoken or opened by Claude Code itself, before the model is called.

On 2026-12-10, #391 gives the ACP adapter of [ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md) the bridge's own tools. ACP has no hook, but the bridge is the client of every prompt turn: it sees the `agent_message_chunk` the agent writes and the calls to its own tools, and it learns the end of a turn from the answer to `session/prompt`.

## Decision

- `aican-spoken-hook`, a console script of `aican-assistant-claude-code` that `aican-claude-settings` registers beside the other hooks, so only in a session the launcher starts, runs on three events, and Claude Code waits for it on each:
  - on `UserPromptSubmit`, it removes the file `assistant.claude_code.spoken_flag`, so that what a turn said counts for it alone;
  - on `PostToolUse` of `reply`, `play` or `end_session`, matched by name, a call of the main agent creates the file `assistant.claude_code.spoken_flag`; a subagent's call does not count;
  - on `Stop`, it reads and removes the file, and blocks the end of the turn with the reason of the session's language when the turn wrote text that is not blank, did not speak, and Claude Code does not already continue because of a stop hook.
- Staying silent on purpose, when someone else talks, when the bridge's acknowledgement already answers, or when there is nothing to say, is ending the turn without text. The reason says so, and asks otherwise to say it with `reply`.
- A stop is never blocked twice in a row: the stop that follows a block carries `stop_hook_active` and always ends the turn, whatever Claude did meanwhile.
- The reason is a sentence of the adapter, in each of the bridge's languages, next to the tools left after a stop: it names Claude Code's tool, `reply`.

### Over ACP

- The check is a mechanism of the ACP adapter, with no hook of any agent. Its domain notes, within a prompt turn, whether the agent wrote text that is not blank and whether it called `reply`, `play` or `end_session` of the bridge's own server. When the last prompt of the turn is answered with text written and nothing said, the adapter sends one more `session/prompt`, the reminder, instead of ending the turn; the turn ends when the reminder is answered, whatever it brings. A turn without text ends in silence, and a turn ended by a stop is never reminded.
- The reminder is `Words.unsaid`, a sentence of the core's language packs, `unsaid_reminder`, in the session's language: it names only the bridge's own tool, `reply`.
- A call of a subagent counts as speaking, since neither MCP-over-ACP nor the HTTP server that serves an agent without it always tells which session called.
- The hook of the Claude Code adapter stays as long as ACP is not proven (#393), and goes with that adapter.

## Consequences

- Over ACP, the reminder is one more prompt turn of the agent, at the cost of a model call; turn taking sees one turn, from the first prompt to the reminder's answer, so the hold music lasts until then.

- A result that comes back from a background task and that Claude only wrote is said one turn later instead of never; the speaker hears it after a short wait.
- A turn that spoke and then wrote more in the terminal still ends: the hook checks that the turn spoke, not that every word was said.
- Each `Stop` and each spoken call starts one process of the hook more, as the tool hook does on each call.
- The activity hook still tells the bridge `idle` at the first stop, so the hold music may fall before the reply that the block brings.
- After an interrupt with Escape, Claude Code runs no `Stop`, but the next turn opens with `UserPromptSubmit`: a call made in the interrupted turn does not count for it.
- Every prompt waits for one more hook, one process, before Claude Code calls the model.
- A future Claude Code that runs `Stop` for subagents, or stops giving `last_assistant_message`, makes the hook block a subagent once or never block: the reference is the check to repeat after an upgrade.

## Alternatives considered

- **Over ACP, saying the text written**, as #389 did, every message of the agent: text written for a screen would be read aloud, and the bridge could not tell what the agent meant to say.
- **Over ACP, a reminder sent as `TurnEnded` then a new turn**: turn taking would see the agent idle, then busy, and drop the hold music in between.

- **Instructions alone**: they are what fails here.
- **Reading the transcript on `Stop`** to find the turn's calls to `reply`: one hook instead of two events, but the reference says the transcript may lag, and a call just made could be missing.
- **Saying the unsaid text with the bridge's voice**: the hook would send `last_assistant_message` to the bridge, which would speak it; nothing would be lost, but text written for a screen, with paths, code and tables, would be read aloud, and the bridge would speak for Claude.
- **A prompt or agent hook asking a model whether the turn was heard**: it could judge a silence, but adds a model call to every turn, and its answer is not deterministic.
- **Clearing the file only on `Stop`**: no hook to wait for before each turn, but a call made in a turn interrupted with Escape would count for the next one.
