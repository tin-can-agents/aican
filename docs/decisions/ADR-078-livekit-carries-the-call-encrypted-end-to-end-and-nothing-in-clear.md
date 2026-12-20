# ADR-078 — LiveKit carries the call encrypted end to end, and nothing in clear

**Date**: 2026-12-11, amended 2026-12-20
**Status**: accepted; not tried yet in a real call; amended on 2026-12-20: the adapter tells presence too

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

**The key is drawn for each call and sealed for each paired phone.** The bridge draws 256 random bits each time it joins the room, written as text since the Android SDK takes a key as a string, and seals them under HPKE (RFC 9180) for the public key of each phone, with `cryptography`, which provides the whole suite: the hybrid KEM `MLKEM1024-P384` (`0x0051` of IANA's registry), HKDF-SHA384 and AES-256-GCM. It holds as long as either ML-KEM-1024 or P-384 does. On Android, Bouncy Castle has the same KEM from version 1.87 of 2026-11-11, not before (`org.bouncycastle.crypto.hpke.HPKE`, `kem_MLKEM1024_P384`): an envelope sealed and signed by `cryptography` 50.0.2 was verified and opened by Bouncy Castle 1.87 on a JVM on 2026-12-11. The envelopes go in the bridge's participant attributes, which the server sees and cannot open; each is bound to its suite, its phone, its call and its room.

**The bridge signs each envelope.** HPKE's base mode, the only one of `cryptography`, does not authenticate the sender: without a signature, a server that lies could hand a phone a key of its own and pass for the bridge. Each envelope is a JWS (RFC 7515) signed with ML-DSA-87 (RFC 9964) by a key the bridge makes once and keeps, readable by its user only, in a file of its own; a key open to others is refused, and one that cannot be read is neither used nor replaced. Its claims name the phone (`aud`), the room, the suite, the call (`jti`, drawn at random each time the bridge joins the room) and the moment it joined (`iat`), so an envelope serves for no other phone, room, suite nor call, and its type says it signs a call key and nothing else. A phone takes an envelope only when its signature, its type and its claims are right, and refuses one older than the last it took: an envelope a server replays brings back a key that a revoked phone may know. Giving the public key to the phone is the pairing's job.

**A suite has a version.** The versions are a table of IANA's identifiers and of the algorithm of the signature, the version is in the name of each envelope and in what it is bound to, each phone says which versions it knows, and the latest one both sides know is taken: adding a suite is one line of the table, and a phone that does not know it keeps its own. A phone that shares none gets no envelope, and the log says so.

**The paired phones are kept in a file of the bridge's own**, under its state directory, readable by its user only, apart from the settings a person edits. It is read again before each call, so a phone revoked gets no envelope at the next one, and a call with no phone left is not made. `aican transport livekit phones` lists them and `aican transport livekit revoke` revokes them. What pairs a phone, the QR code and the exchange of the keys, waits for the format to be settled with Owncall.

**The bridge makes its own token**, valid five minutes and for one room, with an API key pair of the server kept for it alone. It is a JWT signed by PyJWT, with the claims LiveKit documents. `livekit-api`, which makes the same token, brings an HTTP client the bridge has no other use for, whose licence, `Apache-2.0 AND MIT`, is not in the list of those accepted.

**A speaker is the identity of a LiveKit participant**, which `listened` of `[transport.livekit]` names. The adapter declares `several_speakers`, and `tells_presence`, since the server tells it who joins and leaves the room, and nothing else: what leaves the phone's echo canceller and the delay of the network are unknown to it, and the server drops an identity that joins twice, so two calls cannot overlap.

**The connection is told on the bus**: the SDK reconnects by itself, and when it gives up the adapter joins the room again, with a growing wait.

## Consequences

- Until a phone can be paired, the adapter refuses to start: there is no key.
- The very first frames of a voice may be lost, until the one that proves the key is known.
- A server that kept an envelope a phone has not seen may still hand it over, as long as the phone took no later one: only an exchange between the phone and the bridge before each call, such as the signed request for its token, can close that.
- A bridge that loses its signing key makes another, and every phone pairs again. A bridge whose clock goes back is refused by its phones until it catches up.
- An envelope takes some 9,500 characters, and a LiveKit server gives a participant 64 KiB of attributes: six phones at most.
- A revoked phone keeps the key of the call under way, until the bridge joins the room again.
- The KEM is still a draft of the IETF (`draft-ietf-hpke-pq`, `draft-irtf-cfrg-concrete-hybrid-kems`): its encoding may change, and would take a new version. Owncall needs Bouncy Castle 1.87 or later.
- The secret of an API key pair of LiveKit opens every room of the server; the encryption bounds what its theft gives to rooms, never to sounds.
- The duration of the Opus packets is LiveKit's own: neither SDK lets it be set.
- The server still sees who calls, when, and how much each one speaks.
- **Known limit, provisional**: the sound itself is encrypted with AES-128-GCM, though its key is drawn and sealed with 256 bits, since the Python SDK offers no choice of size. It is lifted, by choosing AES-256 on both sides at once, as soon as the Python SDK offers it ([livekit/rust-sdks#1627](https://github.com/livekit/rust-sdks/issues/1627), open in its pull request 1807); the Android SDK merged its side in [client-sdk-android#1061](https://github.com/livekit/client-sdk-android/pull/1061).
- The SDK's callbacks are asyncio's, forwarded into one anyio stream.

## Alternatives considered

- **A clock of the adapter's own**, every 10 or 20 ms. LiveKit's queue would drift from it.
- **Trusting the identity the server gives**, as the Mumble adapter trusts the certificate's hash. Mumble's hash proves a private key; LiveKit's identity proves only a token, and any holder of the server's API secret can make one.
- **Encryption as a setting, on by default.** A setting can be turned off, and a call in clear would then look like any other.
- **HPKE with X-Wing** (ML-KEM-768 and X25519), the suite first chosen. Its ML-KEM is the middle size of the standard; no X-Wing exists at the larger one.
- **HPKE with P-256**, whose private key can stay in the phone's secure element. It does not resist a quantum computer, and a call recorded today could be opened then.
- **An envelope the receiver's key alone protects.** It says for whom it was made, never by whom.
- **HPKE's authenticated mode.** Neither `cryptography` nor the hybrid KEM has it.
- **A signature of the bridge's own format**, over fields joined by hand. JWS and its registered claims say the same, and Android reads them.
- **The key in LiveKit's data messages.** They are themselves encrypted with that key.
- **The envelopes in the token.** The token travels in an address, which a few phones would make too long.
- **Believing the encryption the server announces.** It is the server that the encryption protects from.
