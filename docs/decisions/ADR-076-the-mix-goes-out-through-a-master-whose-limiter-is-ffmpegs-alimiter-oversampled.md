# ADR-076 — The mix goes out through a master, whose limiter is FFmpeg's alimiter, oversampled

**Date**: 2026-12-11, amended 2026-12-20
**Status**: accepted; amended on 2026-12-20: the range of the ceiling is left to its setting

## Context

The mix of [ADR-067](ADR-067-every-sound-travels-on-a-channel-of-its-kind-with-its-priority-gain-and-behaviour-during-a-pause.md) summed its channels at full precision, then cut the sum to 16 bits: each sample above full scale was flattened, which is heard as a crackle as soon as two loud channels meet or a gain is above 1. A sum cut at full scale also leaves no room for Opus, whose decoder gives back peaks above those it was given.

On #253, the maintainer decided on 2026-12-05 that the output is a mixing console: one gain per channel, the master at unity, and a true-peak limiter in place of the cut, with a ceiling a little below full scale, existing and maintained, with no home-made code, set so that it almost never works, and whose latency is measured.

## Decision

- **The mix goes out through a master.** The domain of the mix gives the sum of its channels, not cut, and states the port `Master`, which turns each sum into the 16-bit frame the transport sends. What the transport sends is also what the echo cancellation and the recording receive, as [ADR-030](ADR-030-the-transport-pulls-what-it-sends-from-one-player.md) and [ADR-052](ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md) want. The master applies no gain.
- **Its limiter is FFmpeg's `alimiter`, between two `aresample`**, in `aican_audio.limiting`, through PyAV, which the bridge already ships. `alimiter` limits the samples it sees, so it sees four times as many of them: at four times the rate, the oversampling ITU-R BS.1770 measures a true peak with, a peak between two samples of the call is a sample. Its automatic level is off: a sound under the ceiling keeps its level.
- **The ceiling is a setting**, `[master] ceiling`, within the range the maintainer gave, which its description states, applied at a reload.
- **The end of a sound comes out in one frame more.** The limiter looks ahead, so it still holds the last milliseconds of a sound when the mix falls silent: the master is asked for a frame even then, and gives it, then nothing.

## Consequences

- The limiter delays all the bridge sends by 5.67 ms, 272 samples at 48 kHz: 5 ms of look-ahead and 0.67 ms for the two resamplings. Measured offline on 2026-12-11, on an impulse. The echo cancellation does not see it, since its reference is taken after the limiter.
- A frame of 20 ms costs 0.13 ms at the median and 0.22 ms at the 99th percentile on the maintainer's machine, only while a sound plays.
- Measured with the ceiling at -1.5 dBTP: -1.50 on sines up to four times full scale, peaks between two samples included, and -1.43 on a noise of the band of a 24 kHz voice, whatever its level. The resampling back to 48 kHz filters what limiting creates above 24 kHz, so a limited sound may pass the ceiling by a little; a white noise of the full band at 2.5 times full scale reaches -0.62.
- A change of the ceiling builds a new limiter, so a sound playing then loses those 5.67 ms.

## Alternatives considered

- **`alimiter` at 48 kHz**: 5 ms, and cheaper, but a limiter of samples: a sine whose peaks fall between two samples came out at +0.8 dBTP under a ceiling of -1.5.
- **The limiter of `loudnorm`**: a true-peak one, but it looks three seconds ahead, which a conversation does not allow.
- **Spotify's pedalboard**: a maintained limiter, under the GPLv3, which the licences allowed here exclude, and no true peak.
- **LSP or x42's dpl, as LV2 plugins**: the reference true-peak limiters on Linux, but as system packages and a plugin host, for one filter the bridge already ships.
- **The limiter of WebRTC's audio processing, through LiveKit**: no ceiling to set, and a limiter of samples.
- **A soft clipper**, as the `tanh` of the voice's gain: it shapes every sample, quiet ones included, instead of almost never working.
