# ADR-027 — The bridge sets the pace of the speech with FFmpeg's atempo

**Date**: 2026-11-15
**Status**: accepted

## Context

The bridge sent the speed to the speech server, and vLLM-Omni stretched Voxtral's audio with librosa's phase vocoder. In a listening test on 2026-11-15, the same sentences at 1.2 sounded robotic stretched that way, and right stretched with FFmpeg's `atempo` filter.

`atempo` overlaps and adds pieces of the waveform where they match best, which keeps the pitch and the transients of speech. FFmpeg's documentation gives it a lower bound, and warns that above an upper one it skips samples rather than blend them, advising a chain of several filters for that. The bridge already has FFmpeg in process: PyAV, which faster-whisper uses to decode audio files ([ADR-021](ADR-021-claude-plays-audio-files-from-one-directory.md)), ships FFmpeg with its filters, `atempo` among them, and runs a filter graph on frames in memory.

The bridge resamples the server's audio to Mumble's rate with soxr.

## Decision

- The bridge no longer sends a speed to the speech server. The speak ability asks a `Stretch` port, `(pcm, rate, factor) -> pcm`, to pace each sentence at the rate the server returned it, before resampling it. The voice entry point plugs in `atempo`, run by PyAV, now a direct dependency.
- The speed accepts only the range one `atempo` filter covers without skipping samples, and a value outside it stops the start.
- The stretching method is part of what identifies a voiced clip, so that clips stretched another way are voiced again.

## Consequences

- The pace is the same whatever the speech server: one that ignores a speed, or one that refuses it when streaming, as vLLM-Omni does, now speaks at the pace set. Streaming the synthesis, set aside partly for that reason when the first sentence was cut after its first clause, no longer conflicts with the pace, though the stretch would then run on chunks.
- The bridge spends CPU on each sentence: about 4 ms for 10 s of speech at 24 kHz, measured on the workstation, against seconds of synthesis.
- Stretching at the server's rate processes fewer samples than at Mumble's, and the resampler then smooths what the stretch leaves.
- A config with a speed accepted before but outside `atempo`'s range stops the start until it is changed.
- The first start after this change voices every acknowledgement and announcement again.

## Alternatives considered

- **Keeping the server's phase vocoder**: no work on the bridge, but it sounded robotic at the pace wanted.
- **Rubber Band**, through FFmpeg's `rubberband` filter or its own library: a library made for stretching, but PyAV's FFmpeg is not built with it, so it would need a system library or another package, for a gain not heard in the test; set aside for now.
- **Chaining `atempo` filters** to widen the range: more code and a quality FFmpeg itself warns about, for paces nobody listens to.
- **FFmpeg as a subprocess**: the same filter, but a process and a WAV round trip per sentence, when PyAV runs it in memory.
- **Stretching after resampling**: more samples for the same result.
