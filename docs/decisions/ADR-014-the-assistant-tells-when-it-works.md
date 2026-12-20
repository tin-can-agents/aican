# ADR-014 — The assistant tells when it works

**Date**: 2026-11-13, amended 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-20: the work of the background agents holds the music after a prompt turn

## Context

The hold music played only after a reply whose `working` flag the agent set. It depended on the agent applying an instruction: on 2026-11-11 it stopped twice while a background agent still worked, because a reply came without the flag, and on 2026-11-13 it stayed silent for 19 s while the agent thought before its first reply, since nothing had announced work yet. Marc does not want the bridge to rely on the agent following such rules.

The bridge is the client of every prompt turn of its agent: it sends each prompt and receives its answer, so it knows when a turn starts and when it ends, whatever the agent writes.

## Decision

- Turn taking counts the assistant as working from the moment the speaker's words are forwarded, and on an `AssistantBusy` event, until an `AssistantIdle` event; the agent's replies do not change it. When the music starts and stops around these events are scenarios of `tests/features/conversation/domain/turn_taking.feature`.
- The assistant's adapter tells these events through the port's `TurnStarted` and `TurnEnded`: a turn starts with the first prompt sent and ends with the last answer received, since the agent may queue a prompt behind another.
- When the last background work has ended, the music has stopped and the assistant ends a turn without a word, the bridge says once, in a fixed sentence, that no work is left (#315), so that the silence is not taken for work that goes on.
- There is no `working` flag in the `reply` tool, its description or the instructions of any language.

## Consequences

- The music no longer depends on what the agent writes, and plays while the agent thinks before its first reply and while it works after a reply.
- The music falls at the end of a prompt turn unless background work is still counted: the agents and commands the bridge follows on its board of agents hold it until they end.
- The bridge's audio is one queue, so the fall of the music plays before the reply's voice and delays it by the length of that fall.

## Alternatives considered

- **Keep the `working` flag as a hint**: two sources of truth, and the one that failed would still be there.
