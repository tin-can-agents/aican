# ADR-039 — The voice goes through a post-processing port, and its speed is one of its effects

**Date**: 2026-11-29
**Status**: accepted, amends [ADR-022](ADR-022-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md) for where the speed is set and who applies `atempo`; amended on 2026-12-06 (#242, #325): the stage lives in the package of the speech adapter, which reads `[post_processing]` for now; amended on 2026-12-11 (#253): the stage is the chain of effects of the voice's channel, behind a port of its own, and `[post_processing]` is gone

## Context

[ADR-022](ADR-022-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md) has the bridge stretch the voice with FFmpeg's `atempo`, at the speech server's rate, before resampling and gain. The speech adapter took a `Pacing` port and the speed, `speech_synthesis.speed`, and `atempo` lived in `libraries/audio/tempo.py`, so the tool sat in a library that any part could import, and the speed sat in the settings of the synthesis.

#89 decides that a part knows only what it needs, through a port: for the speed of the voice, the port is the post-processing stage of #121, speed being one effect among others; each implementation chooses its tool; the settings of a stage speak only of the need at its root, and an adapter keeps its own values in a sub-section named after it. #121 asks for a chain of effects chosen by the settings, and leaves open where it runs, before or after resampling, and whether the gain joins it.

## Decision

- **The post-processing is the chain of effects of the voice's channel** (#253). Its settings sit with the channel, in `[channels.voice.effects]`, and the speech synthesis reads none of them.
- **A port of its own.** The contract `aican-effect` states `Effect`, which takes PCM pushed in pieces and gives PCM, with `end` to flush what it holds back, and `Effects`, a chain that is one effect: `started`, an `Effect` for a sound heard as it arrives; `whole`, the same chain applied once to a whole sound, such as a clip kept; and a `fingerprint` that names what the chain does. The adapters are found in the group `aican.effects`.
- **FFmpeg as its first adapter**, `aican-effect-ffmpeg`: its table holds one `chain`, the list of the effects in the order they apply, each naming its `effect`. The chain is rendered as FFmpeg's `-af`, which is also its fingerprint, and runs through PyAV; an empty chain lets the sound through. The first two effects are `speed`, the `atempo` of [ADR-022](ADR-022-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md), and `compressor`.
- **The speech synthesis is shaped by the chain, without knowing it.** The contract of the speech has `shaped`, which gives the same voice going through a `Shaping`, the shape of `Effects` as the speech needs it: the bridge opens the chain with the voice and shapes one with the other. The adapter applies it where it alone can, on each sentence, streamed or whole, and before it keeps a clip.
- **A clip is a function of its text, its voice and the voice's chain.** The fingerprint of a voice ends with its chain's, so a change of the chain voices the clips kept again, at a reload too, and nothing else of the channel does: its gain is applied in the mix.
- **The chain runs at 48 kHz**, the rate of the call, after the resampling rather than at the server's rate: an effect is the same whatever the speech server, and the same on every channel.

## Consequences

- The core names no filter and reads no setting of an effect; the voice tells the telemetry the fingerprint of its chain, `aican.speech.effects`.
- Another effect is an entry of the adapter's `chain`; another tool is another adapter of the port.
- An older `config.toml` with `[post_processing]`, or `speech_synthesis.speed`, stops the bridge at start with a message that says what to write.
- The fingerprint changes once, so the acknowledgements and announcements are voiced again at the first start.

## Alternatives considered

- **Keeping the speed in `[speech_synthesis]`**: the synthesis would keep a setting it does not use, and a stage of its own would be configured from another one's section.
- **The chain applied by the bridge around the speech synthesis**, with no word in its contract: the synthesis keeps its clips itself, so it would keep them without the effects, and the bridge would apply them at each start, or keep a second cache.
- **The chain handed to the adapter in its section**, as `[post_processing]` was: the adapter would read a section of the core again, and each adapter would build the chain itself.
- **One section per effect**, as `[post_processing.compressor]` was: the order of the effects would be the code's, not the person's.
