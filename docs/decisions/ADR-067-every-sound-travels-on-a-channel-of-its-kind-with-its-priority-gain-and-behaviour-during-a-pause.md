# ADR-067 — Every sound travels on a channel of its kind, with its priority, its gain and its behaviour during a pause

**Date**: 2026-12-08
**Status**: proposed

## Context

#234: every sound that goes through the bridge should have a kind, and be handled by the rules of its kind. The mix of [ADR-053](ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md) had four buses in one table of its domain, the voice, a clip, the tools' sound and the hold music, each with a priority and a flow. A bus had no place for a treatment, such as a gain, and none knew a pause of listening (#122). An alarm and a notification had no kind of their own: a notification was a sentence on the voice. The loudness of the clips and of the hold music was set apart, in `clips.volume` and `hold_music.volume`, and applied by each source before the mix.

The maintainer decided on 2026-11-30 and 2026-12-02, on #234, after Android's audio attributes and notification channels: alarm and notification are two kinds, each with its channel, out of the voice's; the user's settings, not the program, decide how a channel behaves; during a pause of listening an alarm passes, a notification waits for the resume, music pauses and speech pauses. On 2026-12-08 the maintainer settled the order, voice, alarm, notification, clip, programs, hold music; that a clip pauses under a ring or a beep and plays on, that music goes down under them, and that they go down under the voice; and that this change is the core only. The first treatment is a pure gain per channel, as Q1 of #253 decided.

On main, nothing rings or beeps yet: the ring of an alarm and the beep of a notification are asked by #124. A notification's sentence is said at the next pause, as #124 decided on 2026-12-03, and the maintainer decided on 2026-12-08 that it stays on the voice.

## Decision

- **A channel is a value of the mix's domain.** Its kind is one of six, `VOICE`, `ALARM`, `NOTIFICATION`, `CLIP`, `PROGRAMS` and `HOLD_MUSIC`. Its priority and its flow come from one table of the domain, `RANKS`, which replaces `BUSES`, in that order of priority; the alarm and the notification play at once, as the hold music does. Its gain and its behaviour during a pause come from the settings. The mix holds its channels, and its rules read only from them: adding a kind is a line of the table and a section of the settings.
- **The bridge sets the priority and the flow; the settings set the treatment.** No setting moves a channel's priority, as ADR-046 requires. Each channel has a section `[channels.<channel>]`, with `gain` and `during_pause`, reloaded on SIGHUP and applied from the next frame, the sound already queued included.
- **A gain per channel, in the mix.** The domain multiplies each channel by its gain and its level of ducking as it sums them. `clips.volume` and `hold_music.volume` become the gains of the clip's and the hold music's channels, and the old keys are refused with a message naming the new ones. The voice's `speech_synthesis.gain` and its effects stay in the speech adapter, for #253.
- **A behaviour per channel during a pause of listening.** `passes` plays on; `waits` stops where it is, holds down no other channel, and plays on from there once listening resumes, the whole turn waiting with it when it plays in turn, which the mix tells as a pause of what plays in turn; `goes_on_unheard` moves on without being heard nor holding down any other channel. The mix and its player take the pause of listening, which nothing switches on before #122.
- **A port per channel.** The mix's domain states the port of a channel, `Output`, with `play`, `stop` and `queued`; the player gives one per kind. The bridge's own producers each play through the output of their channel: the voice and the notifications said through the voice's, the clips through the clip's, the hold and startup music through the hold music's, the tools' sound through the programs'. The outputs of the alarm and of the notification are ready for the ring and the beep of #124.
- **The assistant stops a clip through the port of the assistant.** The contract `aican-assistant` gains the update `ClipStopRequested`, which an adapter sends when the agent asks to stop the clip, and the words of its tool; the Claude Code adapter serves it as `stop_clip`, beside `play`. The ACP adapter serves no tool of the bridge yet: `stop_clip` comes with `play` in #391.
- **The programs keep one entry.** The tools' sound keeps the single output of ADR-035, whose contract this change leaves alone, and lands on the programs' channel. An entry per channel declared with each tool, the pause of a player over MPRIS when its channel reaches nothing, and voice orders aimed at a channel are left to #433.

## Consequences

- An alarm rings over a song and over a clip, which pauses under it and plays on, and goes down under a voice; a notification goes down under an alarm and a voice. No sound of the bridge uses these two channels until #124 gives them one.
- The hold music is lowered in the mix rather than by its source, so a change of its gain no longer rebuilds it, and the startup music, on the same channel, follows it.
- A channel at a gain other than 1 is ramped in pure Python on every frame it plays, as a channel whose level moves already was as long as it plays, such as the hold music below its full loudness.
- A notification still says its sentence on the voice, and so keeps the voice's priority and its behaviour during a pause.

## Alternatives considered

- **The notification's sentence on the notification channel**: it would play at once and go down under a voice, so a reply would play over it, against the decision of #124 that a reply waits for its end, and the announcement of the agents said in the same step would overlap it. The maintainer kept it on the voice.
- **The priorities in the settings**: Android lets the user tune a channel, not rank it above another; a priority in the settings would let a configuration put a sound above the voice, which ADR-046 forbids.
- **A gain applied by each source, as before**: each source would scale its own sound, and a sound added later to a channel would need its own volume; a treatment of the channel applies to everything on it.
- **One interface per channel**: six protocols with the same three methods; one port, `Output`, given once per kind, says the same.
- **Distinct behaviours for a sentence paused and a notification held**: in the mix both stop where they are and play on once listening resumes; two names for one behaviour would be a rule proper to a source.
- **The routing of `media.role` by WirePlumber**: its role-based policy ships off by default and needs WirePlumber 0.5.4, which the development machine does not have; the declared entry per tool, decided first on #234, comes with the follow-up ticket.
