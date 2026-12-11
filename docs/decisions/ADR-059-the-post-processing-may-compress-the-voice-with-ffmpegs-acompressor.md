# ADR-059 — The post-processing may compress the voice, with FFmpeg's acompressor

**Date**: 2026-12-02
**Status**: proposed, extends [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) with a second effect; amended on 2026-12-11 (#253): the compressor is an effect of the chain of the voice's channel, on when it is listed

## Context

The speech server's voice keeps the dynamics of each sentence: a soft word or the soft end of a sentence is lost under the hold music, the sound of a tool or the noise around a person who listens on the move. A dynamic range compressor is the standard tool to narrow the gap between the loud and the soft parts of speech. [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) made the post-processing a port with FFmpeg as its adapter, `atempo` its only effect, and left a list of effects in the settings until a second effect could try its shape.

## Decision

- **FFmpeg's `acompressor`, an effect of the chain**, where the list puts it, as [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) says.
- **Settings in its entry of the chain.** The compressor is off unless listed, and its values are said in the units of every compressor, dB and milliseconds, and handed to FFmpeg as the linear amplitudes it takes; their bounds are FFmpeg's own, and their starting values common ones for speech.

## Consequences

- Nothing changes until the compressor is listed; listing it voices every cached clip again once.
- The values are a starting point, to be set by ear: the tests only show, on a synthetic signal, that the gap between a loud and a soft passage narrows.

## Alternatives considered

- **FFmpeg's `dynaudnorm` or `speechnorm`**: they even out the level over seconds rather than within a word, with settings further from those of a compressor that a person knows; `acompressor` is the textbook tool and leaves room for a normaliser later.
- **`loudnorm`**: it targets an integrated loudness over the whole programme and needs two passes for its precise mode, which a voice streamed sentence by sentence does not allow; it evens out the loudness of the sentences, which is the normaliser of [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md), not the dynamics within one.
- **Threshold and makeup as FFmpeg's linear values**: exact to the tool, but no one sets a compressor in amplitudes, and the settings would speak the adapter's language rather than the need's.
