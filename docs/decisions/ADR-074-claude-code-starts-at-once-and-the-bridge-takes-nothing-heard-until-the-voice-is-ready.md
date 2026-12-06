# ADR-074 — Claude Code starts at once and the bridge takes nothing heard until the voice is ready

**Date**: 2026-12-02
**Status**: proposed, supersedes the launcher's wait of [ADR-042](ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) and keeps its unit readiness, its warning and the check of the `reply` tool; amends [ADR-011](ADR-011-a-goodbye-ends-claude-code-with-sigterm.md): the SIGTERM of a goodbye reaches the launcher, which passes it on to Claude Code

## Context

[ADR-042](ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) made `scripts/claude-voice.sh` wait for Voxtral to load before starting Claude Code. Claude Code's development channel confirmation, which the user validates with Enter, came only after that wait, so the user had to stay at the computer to start a voice session (#246). The speaker on the phone heard nothing meanwhile: the bridge was not on Mumble yet, and the greeting and the warning are voiced by Voxtral (#119). And once a session ended, nothing stopped Voxtral, since the launcher had replaced itself with `claude`: on 2026-12-01 its unit still held most of the GPU's memory hours after the last session (#248).

The bridge already joins Mumble before the voice is ready; only its greeting waited for Voxtral's health, while hearing, transcription and forwarding started at once.

## Decision

Marc decided on 2026-12-02 to start in parallel and to stop Voxtral with the session.

- **The launcher starts Claude Code at once.** When Voxtral's health does not answer, `claude-voice.sh` queues Voxtral's unit without waiting for it, and starts Claude Code. The unit keeps the readiness of ADR-042.
- **The bridge takes nothing heard until the voice is ready.** Turn taking holds whether the voice is ready, a rule written as Gherkin scenarios: until then, what is heard reaches neither the assistant nor the direct orders of [ADR-066](ADR-066-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md). The `reply` tool keeps its health check.
- **The bridge says that the voice is starting, from its cache.** The notice is a sentence of the language pack and one of the announcements: it is voiced once the voice is ready and kept in their cache under the voice's fingerprint, so a later start reads it from the disk before Voxtral answers.
- **A startup music of its own.** `hold_music.startup_source` takes the same sources as the hold music and plays through the same player, on the music layer, so it goes down under every voice as [ADR-065](ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md) says. No sound ships with the bridge.
- **The session ends with Voxtral.** The launcher no longer replaces itself with `claude`: it runs Claude Code as a child, stops Voxtral when it exits, whoever started the unit, so one session runs at a time, and passes the signals on to it, so that Claude Code keeps the terminal. The bridge still sends a goodbye's SIGTERM to the launcher's process ID, which reaches Claude Code that way.
- **Words heard during the load are dropped.** #119 left open whether to keep them for Claude; they are dropped, since Claude answering a stale « tu m'entends ? » once the voice is back would be worse than asking again. This point is to be confirmed by Marc after the first sessions.

## Consequences

- Claude Code's confirmation comes within seconds, and the speaker hears a notice, then music, instead of silence.
- A request said during the load is lost and must be repeated; the sentence that says the voice is ready invites it.
- Every session starts Voxtral cold: the cost Marc accepted for a free GPU between sessions. A second session loses its voice when the first one ends.
- A Voxtral that never becomes ready fails its unit; the bridge then keeps waiting with its music, and only the log and `voxtral.sh logs` say why.
- Two more sentences in each language pack; the translations other than French and English wait for a review by a speaker of each language.
- The launcher's handling of the terminal and of the signals is tried with fakes of `claude` in a pseudo-terminal, not on a real session.

## Alternatives considered

- **Keeping the launcher's wait.** It is ADR-042, and the confirmation that waits for it.
- **A sound generated in code for the startup**, proposed on #119: no file to choose, but a tone is less clear than a sentence, and the hold music's mechanism already plays any sound Marc picks.
- **A notice shipped with the language packs.** It would be synthesized audio committed to the repository, the product of a tool, which [ADR-006](ADR-006-generated-diagrams-never-committed.md) refuses; and it would not be in the session's voice.
- **Keeping the words heard during the load for Claude.** Set aside for now, as above.
- **Stopping only a Voxtral the launcher started.** It would leave the GPU taken after a session whose Voxtral was already running, which is the case of #248.
