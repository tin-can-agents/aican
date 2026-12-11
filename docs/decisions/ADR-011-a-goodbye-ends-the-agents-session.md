# ADR-011 — A goodbye ends the agent's session

**Date**: 2026-11-11, amended 2026-12-10 and 2026-12-11
**Status**: accepted

## Context

Ending a voice session meant leaving Mumla and closing the terminal by hand, which the speaker cannot do without a screen (#6). Saying it is over, in any words, should end the conversation and the agent, after a goodbye the speaker hears.

The maintainer decided on 2026-12-07 (#392) that the bridge, which becomes a service, stays up after a goodbye and waits: only the agent is quit, and a new call launches a new one, for a new conversation.

The bridge reaches its agent over the Agent Client Protocol v1 and launches it itself, as a child process. ACP v1 ends a session with `session/close`: nothing needs a signal sent to a process the bridge did not start.

## Decision

- The bridge exposes a tool, `end_session`, next to `reply`, in its own MCP server, `voice`, served over ACP, or over HTTP to an agent without MCP-over-ACP. Its `text` is the goodbye. The agent calls it when the speaker says the session is over, asking for confirmation when in doubt; the instructions say a mere stop ends the work, not the session.
- The goodbye joins the replies in order, as a reply that ends the session, and turn taking orders the bridge to leave once it has played; what a noise or words over it do are scenarios of `tests/features/conversation/domain/turn_taking.feature`.
- Leaving sends `session/close`, then stops the agent's process, which the bridge launched: its standard input is closed, and it is terminated, then killed, if it does not end on its own. No signal is sent to anything the bridge did not start.
- Only the agent is quit. The bridge keeps its place on the transport and its engines loaded, until it goes to sleep (#414), and waits for a new call, the arrival of someone it listens to, which the transport tells, or `aican session start`; it then launches a new agent and greets. An arrival before the goodbye is not a new call. Until then, turn taking takes nothing it hears and keeps nothing of the conversation that ended, as its scenarios tell.
- The session that a goodbye closed is forgotten: the adapter removes the id it saved, so that the next agent starts a new session, without the notice that the previous one could not be picked up. A bridge stopped without a goodbye still reloads its session.
- While agents are at work, the goodbye is not said: the bridge asks aloud whether to stop everything, and the agent, told so, calls `end_session` again when the speaker agrees.
- The tools the user accepted are read again for each new agent.
- An agent that stops by itself, without a goodbye, still ends the bridge, which reloads the session at its next start.
- The bridge allows `end_session` without asking, as it does every tool of its own server, since the speaker has no screen to answer a permission prompt; after a stop, it allows only `reply`.

## Consequences

- A whole conversation ends by voice, and a new call starts another at once, without loading any engine again.
- The speech server keeps the GPU between two calls, until the bridge goes to sleep.
- A transport that tells no arrival, such as the machine's microphone and speakers, brings no new call by itself: the bridge goes to sleep at the goodbye, and `aican session start` wakes it.
- Someone who stays in the call after the goodbye leaves it and comes back, or runs `aican session start`, to call again.
- While a stop is in force, `end_session` is refused like every tool of the bridge's own server but `reply`.

## Alternatives considered

- **Ending the bridge with the agent**, as first decided: a new call would wait for the speech server to load, about two minutes, and something else would have to see the call come.
- **Speech after a goodbye as a new call.** The end of a sentence said over the goodbye would launch an agent at once, and the bridge would listen all the time, which #414 refuses.
- **A keyword recognised by the bridge itself**, such as the end route of the acknowledgements: ruled out in #6. A phrase said in passing would cut the session too abruptly, and the agent could not ask for confirmation.
- **Asking the speaker to close the terminal**: what #6 sets out to avoid.
