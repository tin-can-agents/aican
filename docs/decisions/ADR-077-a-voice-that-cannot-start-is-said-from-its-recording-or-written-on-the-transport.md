# ADR-077 — A voice that cannot start is said from its recording, or written on the transport

**Date**: 2026-12-11, amended 2026-12-20
**Status**: accepted; amended on 2026-12-20: accepted, as built

## Context

The speech adapter queues Voxtral's unit without waiting for it ([ADR-060](ADR-060-the-agent-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)), and nothing looked at the unit afterwards. A unit that failed left the bridge playing its startup music for ever, asking the server's health every half second, while the person on the phone waited for a voice that would never come (#309).

## Decision

- **The adapter follows the unit it queued**, through its script, until the server is up or the unit has stopped for good, its restarts exhausted ([ADR-062](ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)). A unit that has stopped is published as a problem that could not start, with where to look, as a script that fails already was. The adapter then goes on asking for the health, rarely, so that a server started by hand is found.
- **The bridge tells the two failures apart by the category of the problem**: a voice in trouble but recovering is waited for; one that could not start is said. It knows neither Voxtral nor systemd.
- **It is said with a recording**, one of the announcements kept in the voice's cache, as the notice that the voice is starting is.
- **Without a recording, it is written.** The transport contract gains `write`, which writes a message where the people of the call read it, and answers whether it could. Mumble writes it in the bridge's channel; LiveKit, which lets nothing out in clear, and the machine's own devices answer that they cannot. Then only the log says it.

## Consequences

- The person learns that the voice will not come, and the startup music stops.
- Words heard are still dropped; a voice that comes at last greets as usual.
- A first start whose voice fails, with no recording yet, is silent on a transport that writes nothing.

## Alternatives considered

- **A second voice to say it**, such as a synthesizer on the processor: one more engine and model, for one sentence.
- **systemd's D-Bus interface to follow the unit**: the script already starts, stops and reads it through systemctl, and the adapter would need a D-Bus client.
- **A delay after which the voice is said lost**: Voxtral may take from one to ten minutes to load, so the delay would be either wrong or useless.
