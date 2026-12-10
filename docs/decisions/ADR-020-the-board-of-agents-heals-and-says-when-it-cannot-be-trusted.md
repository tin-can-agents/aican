# ADR-020 — The board of agents heals and says when it cannot be trusted

**Date**: 2026-11-14, amended 2026-12-10
**Status**: accepted, amends [ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md) for the rules of the board

## Context

The board of agents ([ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)) is only useful if the agent can rely on it completely. On 2026-11-14 it was wrong in two ways ([#55](https://github.com/tin-can-agents/aican/issues/55)):

- What fed the board died silently, from 20:32:27 on: nothing reached the bridge, whose log stayed silent, and the board kept answering with its last state: two agents finished were still at work, and one started was missing.
- On a resume, the end of an agent and its new start came with the same id, 65 ms apart. The board added a second agent, lost the first start time, and listed the agent twice among the finished.

The bridge's log showed that every message forwarded to the agent brought news that it worked within a second, even while it worked, and within three seconds at worst.

## Decision

- **The board knows when it may be stale.** It notes the first message forwarded since the assistant last said it works, and when too long passes without it, the `board` tool tells the agent that the board is not reliable, since when and why, until a list of the agents at work reconciles it. The board's domain holds the rules, tested in `tests/features/conversation/domain/test_board.py`, and [Diagnose](../diagnose.md) the log lines.
- **A resume reopens the same entry.** A start for an agent found among the finished moves it back to work, so that an agent appears at most once on the board.
- **The board heals from the assistant's own list.** When an end of turn or an agent's end carries the agents still at work, as the port allows, the board reconciles its agents with that list; only a start reopens an entry.

## Consequences

- A message forwarded while the agent thinks long may make the board unreliable for a while, though nothing was lost; it is reliable again at the next list of the agents at work.
- A board made reliable again by a reconciliation is exact for the agents listed, but the agents that finished during the silence have no last message.
- An agent added by reconciliation is counted from the moment it was seen, not from its real start, which nothing told.
- A resume is a change of the count like any other: going from three agents to two then three again in 65 ms may be said twice when nobody speaks.
- An assistant that never lists its agents at work never reconciles the board: an agent whose end was lost stays at work until the bridge stops.

## Alternatives considered

- **Expect any news, not only that the agent works, after a forwarded message**: an agent starting or finishing does not prove that the message reached the agent.
- **Reopen a finished agent that the list shows as running**: it would bring back an agent whose end was heard just before a list read a moment earlier, as a ghost until the next list.
- **Finish every agent at work missing from the list**: an agent started by another agent may never be listed, and would be finished while it runs.
