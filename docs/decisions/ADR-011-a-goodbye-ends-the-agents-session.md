# ADR-011 — A goodbye ends the agent's session

**Date**: 2026-11-11, amended 2026-12-10
**Status**: accepted

## Context

Ending a voice session meant leaving Mumla and closing the terminal by hand, which the speaker cannot do without a screen (#6). Saying it is over, in any words, should end everything: the bridge and the agent it serves, after a goodbye the speaker hears.

The bridge reaches its agent over the Agent Client Protocol v1 and launches it itself, as a child process. ACP v1 ends a session with `session/close`: nothing needs a signal sent to a process the bridge did not start.

## Decision

- The bridge exposes a tool, `end_session`, next to `reply`, in its own MCP server, `voice`, served over ACP, or over HTTP to an agent without MCP-over-ACP. Its `text` is the goodbye. The agent calls it when the speaker says the session is over, asking for confirmation when in doubt; the instructions say a mere stop ends the work, not the session.
- The goodbye joins the replies in order, as a reply that ends the session, and turn taking orders the bridge to leave once it has played; what a noise or words over it do are scenarios of `tests/features/conversation/domain/turn_taking.feature`.
- Leaving sends `session/close`, then stops the agent's process, which the bridge launched: its standard input is closed, and it is terminated, then killed, if it does not end on its own. No signal is sent to anything the bridge did not start.
- The bridge allows `end_session` without asking, as it does every tool of its own server, since the speaker has no screen to answer a permission prompt; after a stop, it allows only `reply`.

## Consequences

- A whole session ends by voice. The bridge ends with the conversation and the agent with it, and the session the agent saved on its disk is reloaded at the next start.
- While a stop is in force, `end_session` is refused like every tool of the bridge's own server but `reply`.

## Alternatives considered

- **A keyword recognised by the bridge itself**, such as the end route of the acknowledgements: ruled out in #6. A phrase said in passing would cut the session too abruptly, and the agent could not ask for confirmation.
- **Asking the speaker to close the terminal**: what #6 sets out to avoid.
