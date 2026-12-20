# ADR-030 — The transport pulls what it sends from one player

**Date**: 2026-11-16, amended 2026-12-06 and 2026-12-20
**Status**: accepted, details the audio output of [ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md); amended on 2026-12-06 (#262, #318, #323): the transport gives the time each pulled frame leaves the speaker, the reference is dated by it, and the port's audio has one canonical format; amended on 2026-12-20: each kind of sound has a channel of its own, ranked by priority, a lower channel goes down under a higher one, stopping drops the lower channels in turn only, the reference is also handed to the recording and the input processing, and a clip's lead keeps the queue short

## Context

ADR-027 puts one player behind a port, mixing the bridge's voice, the clips of `play` and the hold music, the only writer to the transport's sending side, and giving the signal it played as the reference for echo cancellation (#35). Until #86, the voice and the hold music each wrote to the transport's `play`, which queued the audio in pymumble's `PcmBuffer`, and the conversation's `stop` cleared it. Nothing mixed: the hold music's fall and the voice that followed it were only queued one after the other. pymumble pulls a frame of 20 ms from its audio source on each tick of its own clock, `AudioSource.read(size)`; discord.py pulls the same way, while LiveKit takes frames pushed at its pace.

The issue asks for no change in what the speaker hears.

## Decision

- **The transport pulls.** Its port loses `play` and `stop`; `carry` takes an `Outgoing` port, which gives the next frame of a size the transport asks for, or nothing until a whole frame is ready. Mumble hands it to pymumble as the audio source of each connection. A transport that takes pushed frames runs its own loop and pulls the same port. The clock of the device or of the network is the master: the bridge never paces what it sends.
- **Each pull says when it will be heard.** `Outgoing` takes, beside the size, `due`: the transport's best estimate of the time the first sample of the frame leaves the speaker, on the bridge's clock, from its library's latency figures. The size is a whole multiple of 10 ms.
- **One canonical format.** The port's audio is PCM s16, mono, at 48 kHz, in both directions, the highest format any transport studied needs. Each adapter converts to and from what its library takes; the rate is no longer a property of the transport that callers read.
- **One player owns the mix**, in the `mix` ability of the speaking feature, and is that `Outgoing` port. Producers play through a channel, one per kind of sound, ranked by priority in one table of the mix's domain: the voice, which carries the assistant's voice, the acknowledgements, the announcements and the notifications said; the signals that mark the listening's pause and its resume; an alarm; a notification's sound; a clip asked; the sound of the user's programs; the hold music. Each producer keeps its own port, since features never import each other; the entry point hands each the channel of its kind.
- **A lower channel goes down under a higher one.** What sounds on a channel, or the speaker's voice, lowers the channels below it, and they come back up once it is quiet; a channel in turn, such as the clip, follows the voice rather than going under it. Stopping a channel drops its sound and that of the lower channels that play in turn, never the programs' sound nor the hold music.
- **The mix is pure**, in the ability's `domain`, with the standard library only: how the layers follow and meet is a rule of that domain, and changing it, such as the music fading under the voice, changes that rule alone.
- **The reference is each frame pulled**, handed to a `Reference` port dated by the `due` the transport gave with the pull, not by the time of the pull: what was sent, when it is heard, mixed. The entry point hands it to each of its listeners the settings turn on: the recording of what is played and the processing of what is heard, which cancels its echo. A transport that cannot estimate it exactly says so through its capabilities, and the bridge then follows the delay of the echo itself.

## Consequences

- Mixing happens as a frame leaves, so a sound queued late still mixes with what has not been sent yet, and the reference no longer guesses what the transport still holds: the transport, which knows its buffers, dates it.
- The Mumble adapter pulls the player with the size and the time of each frame, and its frames carry `at`, `position` and their speaker; it has no rate of its own that callers read.
- The queue has no bound, where pymumble's buffer had one; what each producer queues ahead keeps it short: a clip is sent a bounded lead ahead of the time it takes to play, and the hold music only as far as its channel plays it.
- Summing in pure Python costs about 0.12 ms per frame of 20 ms with two layers sounding, measured on the development machine, on the event loop. A layer keeps its position in its audio rather than slicing it, so a long clip costs no more per frame.
- The recorder, which sends nothing, gives a silent `Outgoing`.

## Alternatives considered

- **The player pushing frames to the transport on its own clock**, keeping `play`: two clocks pacing the same audio, a lead to choose between gaps and latency, and a reference that guesses when each frame left.
- **The player writing ahead into the transport's buffer**, as the producers did: what is written can no longer be mixed with a sound that comes later, and the reference again guesses the timing.
- **Clips on the voice's channel**: turn taking plays them in turn with the sentences of a reply, but nothing would then tell a clip from the voice, to pause it under the speaker rather than cut it, or to lower the sounds below it.
- **Mixing with NumPy in an implementation**: faster, but the rule of how layers meet would leave the pure domain, its property tests and mutation testing.
