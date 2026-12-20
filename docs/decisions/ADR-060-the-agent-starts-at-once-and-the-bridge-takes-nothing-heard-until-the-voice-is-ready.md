# ADR-060 — The agent starts at once and the bridge takes nothing heard until the voice is ready

**Date**: 2026-12-02, amended 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-06 (#242, #325): the speech adapter publishes its own readiness on the bus, and the bridge, the `reply` tool included, reads it there; amended on 2026-12-07 (#332): the speech adapter starts and stops Voxtral; amended on 2026-12-10: the bridge, which launches the agent, starts at once; keeps the unit readiness, the warning and the check of the `reply` tool of [ADR-033](ADR-033-the-voice-server-is-ready-when-its-health-answers-and-a-lost-voice-is-said.md); amended on 2026-12-20: accepted, as built, and a Voxtral whose process ends fails its unit at once

## Context

Waiting for Voxtral to load before starting the session kept the user at the computer until the agent was up, about two minutes (#246). The speaker on the phone heard nothing meanwhile: the bridge was not on Mumble yet, and the greeting and the warning of [ADR-033](ADR-033-the-voice-server-is-ready-when-its-health-answers-and-a-lost-voice-is-said.md) are voiced by Voxtral (#119). And once a session ended, nothing stopped Voxtral: on 2026-12-01 its unit still held most of the GPU's memory hours after the last session (#248).

The bridge already joins Mumble before the voice is ready; only its greeting waited for Voxtral's health, while hearing, transcription and forwarding started at once.

## Decision

Marc decided on 2026-12-02 to start in parallel and to stop Voxtral with the session.

- **The bridge launches the agent at once when it wakes** (#414). It does not wait for the speech server: the speech adapter, when it opens in the bridge, queues Voxtral's unit without waiting for it when Voxtral's health does not answer. The unit keeps the readiness of ADR-033.
- **The bridge takes nothing heard until the voice is ready.** Turn taking holds whether the voice is ready, a rule written as Gherkin scenarios: until then, what is heard reaches neither the assistant nor the direct orders of [ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md). The `reply` tool asks the readiness the adapter publishes on the bus of the lifecycle events, and never the speech server.
- **The bridge says that the voice is starting, from its cache**, as soon as it wakes, before it loads anything. The notice is a sentence of the language pack and one of the announcements: it is voiced once the voice is ready and kept in their cache under the voice's fingerprint, so a later start reads it from the disk before Voxtral answers.
- **A startup music of its own.** `hold_music.startup`, with its own `adapter` and `[hold_music.startup.<adapter>]`, takes the same audio sources as the hold music and plays through the same player, on the music layer, so it goes down under every voice as [ADR-053](ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md) says. No sound ships with the bridge.
- **The bridge ends with Voxtral.** The speech adapter stops the Voxtral it started when the bridge closes it, as it does when it goes to sleep, and leaves one started apart. A goodbye does not end the bridge any more ([ADR-011](ADR-011-a-goodbye-ends-the-agents-session.md)): Voxtral stays loaded for the next call, and what is heard until then is not taken, as before the voice is ready.
- **The agent is told of a voice lost during a conversation.** Its `reply` tool refuses to speak while the voice is down and says that the agent will be told; once the voice is back, the bridge prompts the agent with it, so that it says again what was not heard. The sentences lost are not kept and said late by the bridge: only the agent knows which ones still make sense.
- **Words heard during the load are dropped.** #119 left open whether to keep them for the agent; they are dropped, since the agent answering a stale « tu m'entends ? » once the voice is back would be worse than asking again. This point is to be confirmed by Marc after the first sessions.
- **The speech adapter owns its health.** At start it asks the server's health route once and publishes `Ready` when it answers; when it does not, it publishes `Failed` as a problem in trouble but recovering, and asks again with a growing wait until it answers, then publishes `Ready`. While it is ready, it never asks the server by itself. A request that fails publishes `Failed`, and the adapter then asks for the health again, with a wait that grows to a few seconds, then for a sentence, until one is voiced, and publishes `Ready`; a request that succeeds meanwhile does as well (#712). Each is said once. It waits for a lost server and never starts it again: what runs the server restarts it when it crashes, and one stopped by hand was stopped on purpose. It stops asking when it is closed, so a bridge asleep asks nothing. The bridge keeps the last state it heard, since the bus keeps none; it drops what is heard while that state is not `Ready`, says that the voice is starting when the first word was `Failed`, and no longer waits for the server itself.

## Consequences

- The agent is up within seconds, and the speaker hears a notice, then music, instead of silence.
- A request said during the load is lost and must be repeated; the sentence that says the voice is ready invites it.
- Voxtral starts cold each time the bridge wakes, and holds the GPU until it goes to sleep. A second bridge loses its voice when the first one ends.
- A Voxtral that never becomes ready fails its unit, at once when its process ends; the bridge then stops its music and says so.
- Two more sentences in each language pack; the translations other than French and English wait for a review by a speaker of each language.

## Alternatives considered

- **The bridge polling the speech server's health at each reply and at start**, as first built: a second HTTP client to the server in the channel's entry point, and the knowledge of the adapter's health route in the core.
- **Letting only the next request tell that the server is back**, as first built: the `reply` tool is refused while the voice is down, so the agent made no request and the bridge stayed mute (#712).
- **Waiting for the voice before launching the agent.** The user waits at the computer, and the speaker hears nothing.
- **A sound generated in code for the startup**, proposed on #119: no file to choose, but a tone is less clear than a sentence, and the hold music's mechanism already plays any sound Marc picks.
- **A notice shipped with the language packs.** It would be synthesized audio committed to the repository, the product of a tool, which [ADR-006](ADR-006-generated-diagrams-never-committed.md) refuses; and it would not be in the session's voice.
- **Keeping the words heard during the load for the agent.** Set aside for now, as above.
- **Stopping Voxtral whoever started it**, as first built: it stopped a server run on purpose beside the bridge.
