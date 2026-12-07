# ADR-060 — Claude Code starts at once and the bridge takes nothing heard until the voice is ready

**Date**: 2026-12-02
**Status**: proposed; amended on 2026-12-06 (#242, #325): the speech adapter publishes its own readiness on the bus, and the bridge, the `reply` tool included, reads it there; amended on 2026-12-07 (#332): the speech adapter, no longer the launcher, starts and stops Voxtral; supersedes the launcher's wait of [ADR-033](ADR-033-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) and keeps its unit readiness, its warning and the check of the `reply` tool; amends [ADR-011](ADR-011-a-goodbye-ends-claude-code-with-sigterm.md): the SIGTERM of a goodbye reaches the launcher, which passes it on to Claude Code

## Context

[ADR-033](ADR-033-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) made `scripts/claude-voice.sh` wait for Voxtral to load before starting Claude Code. Claude Code's development channel confirmation, which the user validates with Enter, came only after that wait, so the user had to stay at the computer to start a voice session (#246). The speaker on the phone heard nothing meanwhile: the bridge was not on Mumble yet, and the greeting and the warning are voiced by Voxtral (#119). And once a session ended, nothing stopped Voxtral, since the launcher had replaced itself with `claude`: on 2026-12-01 its unit still held most of the GPU's memory hours after the last session (#248).

The bridge already joins Mumble before the voice is ready; only its greeting waited for Voxtral's health, while hearing, transcription and forwarding started at once.

## Decision

Marc decided on 2026-12-02 to start in parallel and to stop Voxtral with the session.

- **The launcher starts Claude Code at once.** It knows no speech server: the speech adapter, when it opens in the bridge, queues Voxtral's unit without waiting for it when Voxtral's health does not answer. The unit keeps the readiness of ADR-033.
- **The bridge takes nothing heard until the voice is ready.** Turn taking holds whether the voice is ready, a rule written as Gherkin scenarios: until then, what is heard reaches neither the assistant nor the direct orders of [ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md). The `reply` tool asks the readiness the adapter publishes on the bus of the lifecycle events, and never the speech server.
- **The bridge says that the voice is starting, from its cache.** The notice is a sentence of the language pack and one of the announcements: it is voiced once the voice is ready and kept in their cache under the voice's fingerprint, so a later start reads it from the disk before Voxtral answers.
- **A startup music of its own.** `hold_music.startup`, with its own `adapter` and `[hold_music.startup.<adapter>]`, takes the same audio sources as the hold music and plays through the same player, on the music layer, so it goes down under every voice as [ADR-053](ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md) says. No sound ships with the bridge.
- **The session ends with Voxtral.** The speech adapter stops the Voxtral it started when the bridge closes it, and leaves one started apart. The launcher no longer replaces itself with `claude`: it runs Claude Code as a child and passes the signals on to it, so that Claude Code keeps the terminal. The bridge still sends a goodbye's SIGTERM to the launcher's process ID, which reaches Claude Code that way.
- **Words heard during the load are dropped.** #119 left open whether to keep them for Claude; they are dropped, since Claude answering a stale « tu m'entends ? » once the voice is back would be worse than asking again. This point is to be confirmed by Marc after the first sessions.

- **The speech adapter owns its health.** At start it asks the server's health route once and publishes `Ready` when it answers; when it does not, it publishes `Failed` as a problem in trouble but recovering, and asks again with a growing wait until it answers, then publishes `Ready`. Afterwards it never asks the server by itself: a request that fails publishes `Failed`, and the next that succeeds publishes `Ready`, each said once. The bridge keeps the last state it heard, since the bus keeps none; it drops what is heard while that state is not `Ready`, says that the voice is starting when the first word was `Failed`, and no longer waits for the server itself.

## Consequences

- Claude Code's confirmation comes within seconds, and the speaker hears a notice, then music, instead of silence.
- A request said during the load is lost and must be repeated; the sentence that says the voice is ready invites it.
- Every session starts Voxtral cold: the cost Marc accepted for a free GPU between sessions. A second session loses its voice when the first one ends.
- A Voxtral that never becomes ready fails its unit; the bridge then keeps waiting with its music, and only the log and `voxtral.sh logs` say why.
- Two more sentences in each language pack; the translations other than French and English wait for a review by a speaker of each language.
- The launcher's handling of the terminal and of the signals is tried with fakes of `claude` in a pseudo-terminal, not on a real session.

## Alternatives considered

- **The bridge polling the speech server's health at each reply and at start**, as first built: a second HTTP client to the server in the channel's entry point, and the knowledge of the adapter's health route in the core.
- **Keeping the launcher's wait.** It is ADR-033, and the confirmation that waits for it.
- **A sound generated in code for the startup**, proposed on #119: no file to choose, but a tone is less clear than a sentence, and the hold music's mechanism already plays any sound Marc picks.
- **A notice shipped with the language packs.** It would be synthesized audio committed to the repository, the product of a tool, which [ADR-006](ADR-006-generated-diagrams-never-committed.md) refuses; and it would not be in the session's voice.
- **Keeping the words heard during the load for Claude.** Set aside for now, as above.
- **Stopping Voxtral whoever started it**, as first built: it stopped a server run on purpose beside the bridge.
