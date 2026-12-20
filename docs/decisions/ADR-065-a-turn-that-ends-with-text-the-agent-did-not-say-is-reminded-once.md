# ADR-065 — A turn that ends with text the agent did not say is reminded once

**Date**: 2026-12-07, amended 2026-12-11, 2026-12-12, 2026-12-13 and 2026-12-19
**Status**: accepted

## Context

In a voice session the speaker has no screen: only what the agent sends through `reply`, `play` or the goodbye of `end_session` is heard. The agent sometimes ends a turn with text written and none of these calls, most often when a background task reports back and a turn opens on its own: the agent writes its summary of the result and stops, and the speaker hears nothing (#395). The instructions already say to answer with `reply`; as for the `working` flag of [ADR-014](ADR-014-the-assistant-tells-when-it-works.md), relying on the agent to follow them is what fails.

The result of a background work may also end with no text at all (#447). `claude-agent-acp` 0.115.1, read from its published package, ends the prompt turn of a client that shows subagents, such as the bridge, while its background work still runs; when that work ends, Claude Code opens a turn of its own, outside any prompt. The client is told neither of its start nor, as such, of its end, and such a turn may speak, write or stay silent. It does end with the `usage_update` that carries its cost, whose `_meta` names its origin under `_claude/origin`: `task-notification`, without a `subkind`, when a background work opened it. The bridge's logs do not record these turns, so nothing there tells how often they end empty.

The bridge is the client of every prompt turn of its agent: it sees the text the agent writes and the calls to its own tools, and it learns the end of a turn from the answer to the prompt.

## Decision

- The check is a mechanism of the assistant's adapter, with no hook of any agent. Its domain counts, within a prompt turn, the characters of the text the agent writes, blanks around each piece left out, and those of what it sends through `reply`, `play` or `end_session` of the bridge's own server. When the last prompt of the turn is answered with text written and nothing said, or with far more written than said, the adapter sends one more prompt, the reminder, instead of ending the turn; the turn ends when the reminder is answered, whatever it brings.
- **A turn that says a little and writes the rest is reminded too**, decided on 2026-12-19 (#862). The agent said « Je te donne la liste complète… » through `reply`, wrote the whole list as text and ended its turn: the turn counted as spoken, and the speaker waited for a list never said. The comparison is of amounts, not of contents, and conservative: the written text must exceed a multiple of what was said and, once something was said, a floor, so that a short note on the screen beside a short reply, such as a path, never brings a reminder. The ratio and the floor are settings of the ACP adapter, `unsaid_ratio` and `unsaid_floor`, read from the adapter's table as the bridge holds it at each answer of the agent, which carries them to the domain, so that they can be tuned from the reminders reported to the telemetry and a reload applies them.
- **The end of a background work is never let pass in silence the first time.** When the agent's turn that reports it is billed and nothing was said since the turn billed before, whether it wrote text or not, the adapter sends the agent one prompt, `Words.unreported`, in a turn of its own; during another prompt's turn, at the end of that turn, whatever that turn says. A turn ended by a stop, or billed while the agent is already reminded, reminds of nothing.
- **The agent tells a final result from a step, and has to tell it twice.** The bridge knows that a work ended, not whether the speaker waits for it: the reminder asks for the result to be said if it is awaited, or for the turn to end without writing if it is only a step of a work that goes on. A step that stays silent is therefore let through at the second silence.
- Staying silent on purpose, when someone else talks, when the bridge's acknowledgement already answers, or when there is nothing to say, is ending the turn without text: a turn without text that reports no background work ends in silence, and a turn ended by a stop is never reminded.
- The reminder is `Words.unsaid`, a sentence of the core's language packs, `unsaid_reminder`, in the session's language: it names only the bridge's own tool, `reply`, and asks the agent to say the text with it or to end the turn without writing anything.
- **A prompt the agent rejects is said, never reminded.** When the agent answers a prompt with an error instead of a stop reason, the adapter says `Words.failed_prompt`, a sentence of the core's language packs, `failed_prompt`, and ends the turn as if it were answered, whatever was written or billed before: a reminder would be one more prompt rejected the same way. On 2026-12-11, a session whose context was full answered every prompt with `Prompt is too long`: each of the speaker's sentences cost two rejected prompts, the user's and its reminder, and ended in silence.
- A call of a subagent counts as speaking, since the bridge's own server is not always told which session called.
- **A compaction of the agent's context is not a turn the agent stayed silent in**, decided on 2026-12-13 (#796). The bridge says it starts and that the words said meanwhile wait, as ADR-029 says; these sentences are the bridge's, so they do not count as the agent speaking, and a turn the compaction alone opened ends with it, with no reminder.

## Consequences

- A result that comes back from a background task and that the agent only wrote is said one prompt later instead of never; the speaker hears it after a short wait.
- The reminder is one more prompt of the agent, at the cost of a model call; turn taking sees one turn, from the first prompt to the reminder's answer, so the hold music lasts until then.
- A turn that spoke and then wrote a little more still ends: the adapter compares how much was written with how much was said, not that every word was said. A turn that said little and wrote a long text meant for the screen, such as code or a table, is reminded once, and the agent then says it or ends without writing.
- Every background work that ends in silence costs one more model call, steps included, and a turn of the conversation. Several works that end together may cost one even when the agent then speaks: `claude-agent-acp` bills each before the one turn that reports them all.
- The report of a background work is known from a field of `claude-agent-acp`, not of ACP: with another agent, or a release that renames it, the end of a background work passes in silence again.
- The reminder belongs to the turn it ends: in a turn the user's words started, the tools stay refused until the agent speaks, as [ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md) says, so a reminded agent says its text before it does anything else.
- A rejected prompt is heard as a failure, the same sentence whatever the error; its reason goes to the log only, since it is the agent's text, in its own language, and may be long.
- An agent that stays silent a second time is not heard: what the speaker then knows is what the bridge says by itself.

## Alternatives considered

- **Instructions alone**: they are what fails here.
- **Saying the text written**, every message of the agent: text written for a screen, with paths, code and tables, would be read aloud, the bridge could not tell what the agent meant to say, and it would speak for the agent.
- **Counting a work as final only when no other one runs**: the result the speaker awaits would wait for the end of unrelated work.
- **Not counting a turn that cost nothing more than the one before**, to leave out the works billed ahead of their report: an agent that gives no real cost would never be reminded.
- **Saying the last message of the agent that ended**: it is written for the main agent, not for the ear, and most steps would be read aloud.
- **A reminder sent as the end of a turn then a new turn**: turn taking would see the agent idle, then busy, and drop the hold music in between.
- **Checking that the text written was said**, by comparing their words: the agent says for the ear what it writes for the screen, in other words and another order, so no comparison of contents tells a summary said from a text left unsaid.
- **Exempting links, paths and code** from the count: a turn that writes only that is rare, and the floor already lets a short one through beside a short reply; the exemption may come later if the reminder proves a nuisance.
- **Asking a model whether the turn was heard**: it could judge a silence, but adds a model call to every turn, and its answer is not deterministic.
