# ADR-058 — The bridge follows the delay of the echo, with GCC-PHAT from pyroomacoustics

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-052](ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md): `reference_delay` and `stream_delay` become the delay the following starts from; amended on 2026-12-06 (#327): the estimator is part of the LiveKit adapter's package; amended on 2026-12-10 (#293): the filter on the words this relied on is gone

## Context

[ADR-052](ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md) hands WebRTC's echo canceller the reference late by a delay measured once. The sessions of 2026-11-30 on a loudspeaker showed the delay of the echo moving by hundreds of milliseconds: it changes when the phone starts playing again after a silence, and it drifts while a take lasts, because the phone's clock and the bridge's do not run at the same rate and the sounds heard are laid one after the other on the bridge's clock. WebRTC kept up while the delay stayed near the one it was told and lost the echo beyond: for minutes, the echo was taken for the speaker's voice, and each cut reply resumed its sentence, whose echo cut it again. The measures are kept in #287.

WebRTC estimates the delay itself, but only within a narrow window after the one it is told, and LiveKit's SDK exposes no setting for it. Estimating the delay between two signals is the classic time delay estimation problem, whose reference method is the generalised cross-correlation with the phase transform, GCC-PHAT (Knapp and Carter, 1976): it whitens both spectra so that the peak stays sharp in a reverberant room. pyroomacoustics, maintained by EPFL's LCAV and published with wheels for Python 3.14, provides it as `pyroomacoustics.sync.correlate(x1, x2, phat=True)`.

## Decision

- **The delay of the echo is estimated, at a steady pace.** `PyroomacousticsDelay`, in the package of the LiveKit input processor, correlates the last of what was heard, before any processing, with what was played over it and before, with GCC-PHAT; the lag of the peak is the delay, the height of the peak its strength.
- **The domain decides whether to follow.** `domain/echo_delay.py` trusts an estimate strong enough and inside the range searched, and moves the delay followed only once trusted estimates in a row agree. The rules are written as Gherkin scenarios, and Hypothesis checks that the delay followed is always where it started or a trusted estimate.
- **The reference takes what the stage does not.** The reference is handed late by the delay followed less the share left to the stage, never below zero. The following starts from the delays ADR-052 set, added.
- **What it needs is kept by the timeline.** The timeline of [ADR-052](ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md) keeps, besides what was played, what was heard, as long as the estimator reads; without following, it keeps what it kept before.
- **Off the event loop.** An estimate costs too much to run on the event loop at its pace: it runs in a worker thread through `anyio.to_thread.run_sync`, as Whisper does; the windows are taken on the event loop, so the thread reads only its own copies.
- **Settings.** `[input_processing.follow]` holds the pace, the windows and the thresholds of the following, which are the bridge's whatever the adapter: they apply at a reload, which keeps the delay followed. What estimates the delay is the adapter's choice, in its own table: `delay_estimator` in `[input_processing.livekit]`, or `none` to keep the delay fixed. A processor gives the bridge its estimator through the port, and the bridge follows only when it gives one.
- **A dependency and a contract.** pyroomacoustics is a dependency of the LiveKit adapter's package, since it serves only the echo canceller; a `protected` contract lets only its module there import it, as [ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md) asks.

## Consequences

- Replayed offline on the takes of 2026-11-30, the echo that looped no longer reaches voice detection, and the voice detected at the start of a reprise nearly vanishes; on takes where the fixed delay was already right, little changes, and the echo that still gets through there is not a matter of delay.
- The speaker's voice keeps its level, as with the delay fixed.
- Until estimates agree, at the start of a session or when the delay jumps, the reference stays where it was, and some echo may get through, as before.
- A spurious estimate could move the reference where there is no echo; with headphones, where nothing comes back, that costs nothing, and the next echo moves it back. The threshold of strength is set above the spurious peaks seen in the replays.
- The LiveKit adapter brings pyroomacoustics and SciPy; pyroomacoustics also declares Cython as a dependency of its install.

## Alternatives considered

- **The delay fixed and set again by hand**, as ADR-052 left it: the delay changes within a session, with each reprise and with the drift of the clocks.
- **A cross-correlation written in numpy**: GCC-PHAT is a few lines, but a maintained library holds the reference implementation.
- **The silence sent between sentences**, so that the phone keeps its playback buffer and the delay no longer changes with each reprise: it touches every listener of the transport, keeps the bridge shown as speaking in Mumble, and leaves the drift of the clocks, which the following absorbs anyway.
- **A larger WebRTC window**: LiveKit's SDK exposes none of AEC3's settings.
- **Following each estimate at once**: a single estimate can be wrong, and moving the reference by a few milliseconds at every estimate makes the canceller start learning again for nothing.
