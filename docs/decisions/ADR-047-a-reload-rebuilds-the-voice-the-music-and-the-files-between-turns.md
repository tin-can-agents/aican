# ADR-047 — A reload rebuilds the voice, the music and the files between turns

**Date**: 2026-11-30
**Status**: accepted

## Context

[ADR-045](ADR-045-the-bridge-reloads-its-free-settings-on-sighup.md) made a SIGHUP reload the settings that change for free. The inventory of #88 counted more that need a value or an adapter rebuilt between turns, with no model to load and no connection to open, and the maintainer chose them as the second step: the voice, which voices every clip again, the hold music, the clips, the echo filter's adapter, the logging, the telemetry files and the wait before a hang is reported.

These differ from the free settings in three ways. Swapping them at any moment could change the voice in the middle of a reply or the hold music while it plays. Building them can fail where a threshold cannot: Voxtral serves a single model, so another model is refused until vLLM restarts, and `dictConfig` validates the free-form `[logging]` section only when it applies it, after closing the running handlers. And a new voice changes the fingerprint of every cached clip: every acknowledgement and announcement has to be voiced again, which from a cold cache takes Voxtral a while. The figures are kept in #287.

## Decision

- **Turn taking decides when.** A `Rebuilt` event marks the conversation as holding a rebuild, and `step` answers with a `TakeRebuilt` command as soon as nothing is said, heard or held. The rule is written as Gherkin scenarios and checked by Hypothesis properties. The shell receives the rebuilt mouths on a stream of its own, since a domain event cannot carry adapters, and takes the latest on `TakeRebuilt`. A synthesis or hold music already started keeps the mouth it was started with.
- **The voice is tried, then voiced in the background.** The new engine shares the running HTTP client. A change of fingerprint first asks the server for one sentence: a refusal keeps the running voice, and the reload logs those keys as refused, so that the same file reloaded later tries them again. Otherwise the whole set of clips is voiced in the background and sent as one rebuild once ready; a newer reload cancels a voicing under way, and the voicing at start goes through the same path.
- **The cache is pruned once the new set is complete**, as at start, so a voicing cancelled halfway removes nothing.
- **What can fail is refused as a value.** The retune callback returns the settings it took. `reapply_logging` applies the new configuration and, when `dictConfig` refuses it, applies the running one again and returns the reason. The reload logs as applied only what changed between the running settings and those taken.
- **The hold music is built again from its source**, which it decodes as it plays, as at start ([ADR-044](ADR-044-hold-music-from-a-live-stream-or-a-subsonic-server-falls-silent-when-they-fail.md)).
- **Shared adapters sit behind switches.** The echo filter and the telemetry are each held by one object that their consumers share: the transcription and the mouth for the filter, the mouth and the audio stall reports for the telemetry. The voice of the notifications that local programs ask for ([ADR-046](ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md)) follows the rebuilt engine. A new adapter takes the switch at once, since neither is heard. Retired telemetry providers are shut down and their files closed; they no longer register a shutdown at exit, which would run twice for retired ones, so the conversation closes the running set when it ends.
- **What the session holds changes in the session.** The session reapplies the logging, gives `watching_hangs` the new wait through a callback, and reads the health route at each check of the reply tool's readiness.
- **Some stay for a restart**: what Claude Code or its hooks received once at launch, and what opens another connection, as ADR-045 says of the language.

## Consequences

- Changing the voice, its speed or its loudness no longer costs a restart of the session; from a cold cache, the old voice goes on while the new set is voiced.
- A voice change that Voxtral refuses is told in the log with its reason, and nothing changes; restarting Voxtral with the new model, then reloading again, applies it.
- Two sets of clips live in memory while the new one is voiced; the cache on disk holds both until the new one is complete.
- The new voice waits for the end of a reply, of the speaker's words and of the hold music; while Claude works for a long time with music playing, it waits until the music stops.
- An echo filter switched on knows none of the sentences said before, so the first echo may get through.
- The telemetry files rebuilt by a reload carry the run attributes now running, and their metrics count from zero again. Exported over OTLP, the global providers stay, and so do their resource attributes.

## Alternatives considered

- **Swapping the adapters at once**: changes the voice mid-reply, or the hold music mid-wait; the moment belongs to turn taking, which knows when nothing is said or held.
- **Waiting in the shell for the conversation to go quiet**: a decision outside the domain, out of reach of its scenarios and properties.
- **Keeping the old voice's clips in the cache**, so that switching back is free: the cache would grow with every voice tried until the next start prunes it; pruning once the set is complete keeps it bounded and behaves as a start does.
- **Swapping the voice before its clips are voiced**: the new voice would answer between acknowledgements in the old one for a minute or more.
- **Trying the new voice by voicing the whole set and refusing on the first failure**: a refusal would come after a delay, and the reload could not tell the running settings what it kept.
- **Validating `[logging]` with a dry run of `dictConfig`**: the standard library has none, and building the handlers outside `dictConfig` would open the log files twice; applying the running configuration again restores what ran.
- **Applying `clips.source`**: the bridge's checks could switch, but Claude would keep naming files in the folders it was told of; that waits for the channel to update its tools' descriptions, as the language does.
