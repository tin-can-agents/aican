# ADR-065 — A turn that ends with text the agent did not say is reminded once

**Date**: 2026-12-07, amended 2026-12-10
**Status**: accepted

## Context

In a voice session the speaker has no screen: only what the agent sends through `reply`, `play` or the goodbye of `end_session` is heard. The agent sometimes ends a turn with text written and none of these calls, most often when a background task reports back and a turn opens on its own: the agent writes its summary of the result and stops, and the speaker hears nothing (#395). The instructions already say to answer with `reply`; as for the `working` flag of [ADR-014](ADR-014-the-assistant-tells-when-it-works.md), relying on the agent to follow them is what fails.

The bridge is the client of every prompt turn of its agent: it sees the text the agent writes and the calls to its own tools, and it learns the end of a turn from the answer to the prompt.

## Decision

- The check is a mechanism of the assistant's adapter, with no hook of any agent. Its domain notes, within a prompt turn, whether the agent wrote text that is not blank and whether it called `reply`, `play` or `end_session` of the bridge's own server. When the last prompt of the turn is answered with text written and nothing said, the adapter sends one more prompt, the reminder, instead of ending the turn; the turn ends when the reminder is answered, whatever it brings.
- Staying silent on purpose, when someone else talks, when the bridge's acknowledgement already answers, or when there is nothing to say, is ending the turn without text: a turn without text ends in silence, and a turn ended by a stop is never reminded.
- The reminder is `Words.unsaid`, a sentence of the core's language packs, `unsaid_reminder`, in the session's language: it names only the bridge's own tool, `reply`, and asks the agent to say the text with it or to end the turn without writing anything.
- A call of a subagent counts as speaking, since the bridge's own server is not always told which session called.

## Consequences

- A result that comes back from a background task and that the agent only wrote is said one prompt later instead of never; the speaker hears it after a short wait.
- The reminder is one more prompt of the agent, at the cost of a model call; turn taking sees one turn, from the first prompt to the reminder's answer, so the hold music lasts until then.
- A turn that spoke and then wrote more still ends: the adapter checks that the turn spoke, not that every word was said.
- A turn that ends with nothing at all, written or said, is never reminded, even when a background work it reports is over.

## Alternatives considered

- **Instructions alone**: they are what fails here.
- **Saying the text written**, every message of the agent: text written for a screen, with paths, code and tables, would be read aloud, the bridge could not tell what the agent meant to say, and it would speak for the agent.
- **A reminder sent as the end of a turn then a new turn**: turn taking would see the agent idle, then busy, and drop the hold music in between.
- **Asking a model whether the turn was heard**: it could judge a silence, but adds a model call to every turn, and its answer is not deterministic.
