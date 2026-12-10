# ADR-057 — Claude Code may write the acknowledgement, and the router stays its fallback

**Date**: 2026-11-30, amended 2026-12-10
**Status**: accepted, as a trial; leaves [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md) as it is: the router still detects a stop, chooses the hold music and stays the default

## Context

The acknowledgement is drawn from the sentences of the route the router understood ([ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md)). It is instant and reviewed, but a good share of real sentences got another kind than a person would pick, and a long question falls back on a neutral sentence that says little. ADR-010 set Haiku aside as a classifier for its round trip and its cost before an acknowledgement due within half a second.

The maintainer asked to try a sentence written by Haiku, paid by the Claude subscription only: no API key, no paid credit, the `claude` program unchanged, and no token read or kept by the bridge. Measured on 2026-11-30 on the speaker's sentences, a `claude -p` started for each sentence came too late, while one process kept open with `--input-format stream-json`, and sessions warmed by a first message before use, wrote their first word well within the wait. The first message of a session, `system` `init`, tells how it is paid. The sentences were often good, but many broke the [principles of the acknowledgements](../configuration.md#add-a-language): they promised an action, announced a stop, spoke of the model's role, or held two sentences. The measures are kept in #287.

## Decision

- **A second adapter behind the acknowledgement port.** The `[acknowledgement]` section names it: `router`, the default and the only one before, or `claude_code`, each a package of its own with its own table.
- **The fallback is a setting.** `[acknowledgement] fallback` names the adapter that speaks when the chosen one has nothing in time, `router` by default. The composition root opens it and hands it to the chosen adapter as an `Acknowledgement` port: Claude Code neither knows nor builds the router.
- **Each owner voices its clips.** The router follows the bridge's voices: it voices its sentences when it is opened, and again each time the speech synthesis is ready or a new voice is coming. The announcements do the same. The composition root records no clip for them.
- **The port is asynchronous.** The conversation's `Acknowledgement` port becomes asynchronous, so that a sentence may take its time; the router's adapter answers at once as before.
- **Claude Code through the subscription only.** The adapter runs the `claude` program as a process kept open that reads stream-json, with no tool, no MCP server, no hook, no thinking, no slash command and no saved session, in an empty folder, with an environment kept to what it needs, so that no API key nor token reaches it. A session whose `init` says it is paid otherwise than by the subscription is refused. Claude Code keeps its own login; the bridge never reads it.
- **Warm sessions, replaced.** A spare session is always started and warmed by a first message, then waits; a session writes a bounded number of sentences and is then replaced by the spare, so that what it wrote before weighs little. Without a warm session, no sentence is asked.
- **Asked from the first piece transcribed.** As soon as a piece of what the speaker said is transcribed, its words are sent, so that the round trip runs during the settle; once the speaker's turn is over, the sentence is awaited a bounded time, then the fallback's sentence is played.
- **The domain checks the sentence.** The check stays in the core, which hands it to the adapter that writes. A pure function of the domain refuses a sentence that breaks a rule of the acknowledgements, some of them the language pack's patterns; its rules are Gherkin scenarios, with Hypothesis properties. A refused sentence is logged with the rule it broke.
- **The router stays master.** Some routes, set in the settings, always get the router's sentence. Whether words ask to stop, bring hold music or approve is still decided from the router's meaning and the language's approvals, never from the written sentence. The sentence played becomes the router's last one, so the router does not repeat it.
- **The prompt is a text of the language pack.** The prompt, the warm-up and the forbidden patterns sit in the `[phrasing]` table of the language pack; a language without one keeps the router with a warning.
- **The words never wait for the acknowledgement, which never reaches the agent** (#260, decided from 2026-12-02 to 2026-12-05). Nothing is sent nor played before the end of the speaker's turn is confirmed. Then, at the same time, the words are forwarded to the agent, alone, and the acknowledgement is chosen, then played. The agent's instructions say once and for all that the bridge acknowledges every message, so that it never acknowledges receipt; when no acknowledgement can be made, nothing is told to the agent. The acknowledgement and the agent's reply race: one ready before any of the reply is heard plays, and the reply waits for its end, an acknowledgement already speaking always finishing first; a reply heard first drops it. Words heard before it is ready, or a cut, drop it too, and announcements and notifications wait for it. Once it plays, it follows the rules of every phrase the bridge says: words said over it stop it, and drop the reply held behind it as a reply cut, the words reaching the agent as an interruption.
- **Words the acknowledgement answers reach the agent too, and the race decides** (decided on 2026-12-10, reversing the decision of 2026-12-06 on #239 to keep them from the agent). Presence, thanks and compliments, the routes marked `answers`, are forwarded at the same instant as any words. When their acknowledgement plays before the agent has replied, that is before a reply of the agent has reached the bridge since the words were sent, the bridge cancels the agent's turn through the port's `cancel()` and drops every reply until the agent says that turn is over; nothing else is sent to the agent. When the agent replied first, nothing is cancelled and both are heard. When the acknowledgement cannot be played, the turn goes on.
- **Told by telemetry.** Each acknowledgement chosen through this adapter is an event with its source and its delays.
- **Reloaded at once.** `[acknowledgement]` is applied by a reload; the adapter needs no rebuild between turns.

## Consequences

- The agent starts on the words as soon as the speaker's turn is over, up to the whole wait of the written sentence sooner than before #260. A late written sentence costs only the acknowledgement, never the agent's time.
- A cancelled turn is not taken back: the words stay in the agent's history, and a tool the agent already started may have run. With Claude Code, which cannot cancel a turn, the agent works on and only its replies are dropped. A reply cannot be tied to a turn, so with a prompt queued behind the cancelled one, its replies are dropped too until the agent is done.
- Turn taking asks for the acknowledgement with a ticket and is told whether it is ready or cannot be made, so a late sentence for words already followed by others is never played.
- With the settings unset, nothing changes but the port's signature.
- With Smart Turn, or a sentence said in pieces, the written sentence is more often late, and the router answers.
- Every piece of speech transcribed and every session started costs a request on the subscription: the spare's warm-up, and the pieces whose sentence is never played. When the subscription's limit is reached, Claude Code answers with an error, the router answers, and the session is replaced.
- Two Claude Code processes stay in memory while the adapter is chosen.
- The rules refuse many of the sentences the trial's prompt wrote, so the router may still say most acknowledgements. The events tell how often each rule refuses, to tune the prompt and the patterns.
- A sentence can still misread the words: the model sees only the transcription, as the router does.
- Claude Code's own flags and the `init` message are not a stable interface: a change in a release may make every session refused, which falls back on the router and is logged.

## Alternatives considered

- **Forwarding the words with their acknowledgement**, as before #260: the agent knew what the speaker heard, but waited for the sentence, up to its whole wait with the written adapter.
- **Holding the reply until the acknowledgement is played, with a time limit**: a limit to tune, where letting the first one ready win needs none.
- **Keeping the words the acknowledgement answers from the agent**, as decided on 2026-12-06: the agent never hears them, and words the acknowledgement could not answer in the end are lost.
- **Telling the agent that the acknowledgement answered**: a message more in its history, where cancelling sends none.
- **Telling the agent once when no acknowledgement can be made**: noise in a history written into a Claude Code session, which cannot be taken back, for an agent that never acknowledges anyway.
- **Sending the words before the end of the turn is confirmed**, with the speculative end of turn of #261: a message written into a Claude Code session can start tools, and `session/cancel` does not take it back.
- **`claude -p` for each sentence**: a process started for each sentence was measured too late for an acknowledgement.
- **The Claude API with a key**: faster to start, but paid apart from the subscription, which the maintainer ruled out.
- **The Agent SDK**: it drives the same `claude` program through the same stream-json, with a dependency more.
- **A small local model**: measured the same day with llama.cpp on the CPU, fast enough, but the quality of its French was not judged; one can come later behind the same port.
- **Trusting the prompt alone**: the trial's sentences broke it often enough that a check in the domain is needed.
- **Letting the written sentence decide the stop or the hold music**: the router's meaning is instant and reviewed, and a stop must not depend on a model's round trip.
- **Asking for the joined words only, at the forward**: simpler, but the round trip would then start after the settle, always late.
