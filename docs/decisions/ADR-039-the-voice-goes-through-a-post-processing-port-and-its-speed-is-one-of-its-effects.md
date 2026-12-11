# ADR-039 — The voice goes through a post-processing port, and its speed is one of its effects

**Date**: 2026-11-29
**Status**: accepted, amends [ADR-022](ADR-022-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md) for where the speed is set and who applies `atempo`; amended on 2026-12-06 (#242, #325): the stage lives in the package of the speech adapter, which reads `[post_processing]` for now; amended on 2026-12-11 (#253): the stage is the chain of effects of the voice's channel, behind a port of its own, and `[post_processing]` is gone

## Context

[ADR-022](ADR-022-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md) has the bridge stretch the voice with FFmpeg's `atempo`, at the speech server's rate, before resampling and gain. The speech adapter took a `Pacing` port and the speed, `speech_synthesis.speed`, and `atempo` lived in `libraries/audio/tempo.py`, so the tool sat in a library that any part could import, and the speed sat in the settings of the synthesis.

#89 decides that a part knows only what it needs, through a port: for the speed of the voice, the port is the post-processing stage of #121, speed being one effect among others; each implementation chooses its tool; the settings of a stage speak only of the need at its root, and an adapter keeps its own values in a sub-section named after it. #121 asks for a chain of effects chosen by the settings, and leaves open where it runs, before or after resampling, and whether the gain joins it.

## Decision

- **The post-processing is the chain of effects of the voice's channel** (#253). Its settings sit with the channel, in `[channels.voice.effects]`, and the speech synthesis reads none of them.
- **A port of its own.** The contract `aican-effect` states `Effect`, which takes PCM pushed in pieces and gives PCM, with `end` to flush what it holds back, and `Effects`, a chain that is one effect: `started`, an `Effect` for a sound heard as it arrives; `whole`, the same chain applied once to a whole sound, such as a clip kept; and a `fingerprint` that names what the chain does. The adapters are found in the group `aican.effects`.
- **FFmpeg as its first adapter**, `aican-effect-ffmpeg`: its table holds one `chain`, the list of the effects in the order they apply, each naming its `effect`. The chain is rendered as FFmpeg's `-af`, which is also its fingerprint, and runs through PyAV; an empty chain lets the sound through. Its effects are `loudness`, `speed`, the `atempo` of [ADR-022](ADR-022-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md), and `compressor`.
- **The voice is normalized in loudness, as EBU R128 measures it**, by default: FFmpeg's `ebur128` measures it, and one gain brings it to the target, so each sentence keeps its own dynamics. A clip is measured whole, then gained, so it stays a function of its text, its voice and the chain. A reply is heard as it arrives: its gain comes from the loudness of all the voice has said before it, and only the first sentence of a voice, with nothing before it, is heard once it is whole.
- **Every channel has its chain**, in its own section, empty by default but the voice's. A chain applies to each sound before the channel's output, so the mix only sums, ducks and gains: to a clip as it is read, to each track of the hold music, and to what each entry of the programs captures. A reload gives the new chain from the next piece of sound. An effect that waits, the `loudness` of a first sound, or that changes the length, `speed`, is accepted on a live channel, where it costs the start or the continuity of the sound.
- **The gain is the channel's**: the former `speech_synthesis.gain` is the gain of `[channels.voice]`, in the mix, where nothing is cut before the sum. The target leaves the peaks of a voice the room they need in 16 bits, and the gain makes it louder.
- **The speech synthesis is shaped by the chain, without knowing it.** The contract of the speech has `shaped`, which gives the same voice going through a `Shaping`, the shape of `Effects` as the speech needs it: the bridge opens the chain with the voice and shapes one with the other. The adapter applies it where it alone can, on each sentence, streamed or whole, and before it keeps a clip.
- **A clip is a function of its text, its voice and the voice's chain.** The fingerprint of a voice ends with its chain's, so a change of the chain voices the clips kept again, at a reload too, and nothing else of the channel does: its gain is applied in the mix.
- **The chain runs at 48 kHz**, the rate of the call, after the resampling rather than at the server's rate: an effect is the same whatever the speech server, and the same on every channel.

## Consequences

- The core names no filter and reads no setting of an effect; the voice tells the telemetry the fingerprint of its chain, `aican.speech.effects`.
- Another effect is an entry of the adapter's `chain`; another tool is another adapter of the port.
- An older `config.toml` with `[post_processing]`, `speech_synthesis.gain` or `speech_synthesis.speed` stops the bridge at start with a message that says what to write.
- The fingerprint changes once, so the acknowledgements and announcements are voiced again at the first start.

## Alternatives considered

- **FFmpeg's `loudnorm` on a reply heard as it arrives**: its one-pass mode looks three seconds ahead, so every reply would start late. Its two-pass mode is, on a voice measured first, the one gain applied here, with a fallback to the one-pass mode when the peaks or the range do not fit.
- **`dynaudnorm` or `speechnorm`**: they follow the level within a sentence, which flattens its dynamics, and neither measures a loudness.
- **The loudness of the last sentence only**: a short or whispered sentence would move the next one; over all the voice has said, the measure settles.
- **Keeping the speed in `[speech_synthesis]`**: the synthesis would keep a setting it does not use, and a stage of its own would be configured from another one's section.
- **The chain applied by the bridge around the speech synthesis**, with no word in its contract: the synthesis keeps its clips itself, so it would keep them without the effects, and the bridge would apply them at each start, or keep a second cache.
- **The chain handed to the adapter in its section**, as `[post_processing]` was: the adapter would read a section of the core again, and each adapter would build the chain itself.
- **One section per effect**, as `[post_processing.compressor]` was: the order of the effects would be the code's, not the person's.
