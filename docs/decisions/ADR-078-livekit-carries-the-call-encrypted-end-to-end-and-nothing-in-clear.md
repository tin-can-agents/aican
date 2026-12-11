# ADR-078 — LiveKit carries the call encrypted end to end, and nothing in clear

**Date**: 2026-12-11
**Status**: accepted; not tried yet in a real call

## Context

The bridge was reached only over Mumble, whose one Python client carries the voice over TCP ([ADR-001](ADR-001-pymumble-rev-as-the-mumble-client.md)), so that a lossy mobile link delays it, and whose phone apps lose the call when the network changes. LiveKit, a WebRTC server one hosts oneself, with SDKs for Python and Android, is the mainstream stack for voice agents; its phone app is [Owncall](https://github.com/marc-gavanier/owncall).

A LiveKit server relays the media, and can read it unless the participants encrypt it between themselves. Whatever the bridge hears becomes an instruction for the agent ([ADR-003](ADR-003-trust-certificates-not-names.md)), and a participant's identity is only what the server says of it: anyone who can make a token can take any identity.

Read in the code of `livekit` 1.3.0 and of the Rust SDK it wraps:

- `AudioSource.capture_frame` waits while the source's queue is full, so the caller needs no clock.
- The SDK sets up the decryption of a remote track, and the encryption of the local one, only when the publication says it is encrypted, and the publication comes from the server. A track the server announces in clear is played in clear, and a voice the server publishes as clear leaves in clear, with end-to-end encryption on.
- The state `OK` of a participant's encryption comes only once one of its frames was decrypted, so it proves that the participant holds the key.
- After a full reconnection the SDK publishes the local track again, before it says it is reconnected.
- The frames are encrypted with AES-128-GCM: the Android SDK can choose 256 bits, the Python one cannot.

## Decision

**A second adapter of the transport port**, `aican-transport-livekit`, registered as `livekit`, beside Mumble, which stays. It uses the package `livekit`, published on PyPI from the repository `livekit/python-sdks` by trusted publishing, which the attestations of the locked version show.

**The bridge never carries a call in clear.** Encryption is not a setting:

- a call is made only with a key: without one, opening the transport fails; `problems()` says nothing of it, since the settings are right and `aican` runs no command, the one that pairs a phone included, while it reports a problem;
- the bridge subscribes by itself to no track, and asks only for the voices published as encrypted;
- a participant is heard only from the moment the key has decrypted its sound, and no more once it does not, once its track ends or once it leaves; its identity alone proves nothing;
- a voice of the bridge that the server publishes as clear, at first or after a reconnection, ends the call before any sound is sent;
- the server is reached over TLS only.

These decisions are one pure state machine, `step(state, event) -> (state, commands)`; the adapter's only module that imports the SDK turns its callbacks into events.

**LiveKit sets the pace.** The bridge pulls 20 ms at once from its player ([ADR-030](ADR-030-the-transport-pulls-what-it-sends-from-one-player.md)) and hands them to `capture_frame`, which waits when the queue is full; the adapter runs no clock. The queue is short, since an interruption must be heard at once, and `discard` empties it. While the connection is interrupted nothing is pulled and the queue is emptied.

**A speaker is the identity of a LiveKit participant**, which `transport.listened` names. The adapter declares `several_speakers` only: what leaves the phone's echo canceller and the delay of the network are unknown to it, and the server drops an identity that joins twice, so two calls cannot overlap.

**The connection is told on the bus**: the SDK reconnects by itself, and when it gives up the adapter joins the room again, with a growing wait.

## Consequences

- Until a phone can be paired, the adapter refuses to start: there is no key.
- The very first frames of a voice may be lost, until the one that proves the key is known.
- The duration of the Opus packets is LiveKit's own: neither SDK lets it be set.
- The server still sees who calls, when, and how much each one speaks.
- A key wrapped with 256 bits protects frames encrypted with 128, until the Python SDK lets the size be chosen.
- The SDK's callbacks are asyncio's, forwarded into one anyio stream.

## Alternatives considered

- **A clock of the adapter's own**, every 10 or 20 ms. LiveKit's queue would drift from it.
- **Trusting the identity the server gives**, as the Mumble adapter trusts the certificate's hash. Mumble's hash proves a private key; LiveKit's identity proves only a token, and any holder of the server's API secret can make one.
- **Encryption as a setting, on by default.** A setting can be turned off, and a call in clear would then look like any other.
- **Believing the encryption the server announces.** It is the server that the encryption protects from.
