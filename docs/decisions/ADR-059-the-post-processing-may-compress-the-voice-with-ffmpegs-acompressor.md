# ADR-059 — The post-processing may compress the voice, with FFmpeg's acompressor

**Date**: 2026-12-02
**Status**: proposed, extends [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) with a second effect

## Context

The speech server's voice keeps the dynamics of each sentence: a soft word or the soft end of a sentence is lost under the hold music, the sound of a tool or the noise around a person who listens on the move. A dynamic range compressor is the standard tool to narrow the gap between the loud and the soft parts of speech. [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) made the post-processing a port with FFmpeg as its adapter, `atempo` its only effect, and left a list of effects in the settings until a second effect could try its shape.

## Decision

- **FFmpeg's `acompressor`, right after `atempo`, in the same graph.** `FfmpegEffects`, in the package of the speech adapter, takes an optional compression and adds the filter, then an `aformat` back to 16-bit samples, since `acompressor` works in doubles. The voice is compressed at the server's rate, before resampling and gain, as [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) keeps the stage.
- **Settings in `[post_processing.compressor]`, as a need of the stage.** The compressor is off unless enabled, and its values are said in the units of every compressor, dB and milliseconds, and handed to FFmpeg as the linear amplitudes it takes; their bounds are FFmpeg's own, and their starting values common ones for speech.
- **The cache follows the compressor.** When enabled, the post-processing's fingerprint adds the compressor and its values, so a change voices the acknowledgements and announcements again, at a reload too. Disabled, the graph and the fingerprint are those of the pace alone: the voice and the cache stay as they were.

## Consequences

- Nothing changes until the compressor is enabled; enabling it voices every cached clip again once.
- The stage now has two effects in a fixed order. A third effect, or a need to reorder them, is the time to decide on a list of effects in the settings.
- The values are a starting point, to be set by ear: the tests only show, on a synthetic signal, that the gap between a loud and a soft passage narrows.

## Alternatives considered

- **FFmpeg's `dynaudnorm` or `speechnorm`**: they even out the level over seconds rather than within a word, with settings further from those of a compressor that a person knows; `acompressor` is the textbook tool and leaves room for a normaliser later.
- **`loudnorm`**: it targets an integrated loudness over the whole programme and needs two passes for its precise mode, which a voice streamed sentence by sentence does not allow.
- **Threshold and makeup as FFmpeg's linear values**: exact to the tool, but no one sets a compressor in amplitudes, and the settings would speak the adapter's language rather than the need's.
- **A list of effects in the settings now**: two effects with a fixed order do not yet need one, as [ADR-039](ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) expected.
