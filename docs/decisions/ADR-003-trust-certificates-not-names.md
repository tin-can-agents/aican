# ADR-003 — Trust certificates, not names

**Date**: 2026-11-10
**Status**: accepted; amended on 2026-12-06 (#323): the transport names each speaker by the certificate hash, and the bridge listens to the people of `transport.listened`; amended on 2026-12-12 (#403): `listened` is a key of the table of each transport, such as `[transport.mumble]`

## Context

Whatever the bridge hears becomes an instruction for the agent it launches, which acts with its owner's permissions. Words that reach it from anyone else are a prompt injection, so the bridge must check the sender's identity before it forwards anything.

The first bridge trusted two things it could not verify:

- **The speaker's user name.** On Mumble, anyone who knows the server password can join under any unregistered name.
- **The server.** Its TLS connection accepted any certificate, so whoever could stand between the bridge and the server could pose as the server and speak to the agent.

Mumble already authenticates with asymmetric keys: every client holds a certificate, and the server passes each user's certificate hash to the others. The server in use is reachable from the LAN and a VPN only, which narrows who could stand in between without removing the risk.

## Decision

- **Listen to certificates.** The Mumble transport names each speaker by the hash of their client certificate, and the bridge only takes audio from the people listed in `listened` of `[transport.mumble]`. A name proves nothing; the private key behind the certificate stays on the phone.
- **Pin the server's certificate.** The bridge trusts only the certificate given as `server_certificate`, refuses protocols older than TLS 1.2, and skips the host name check that a self-signed Murmur certificate cannot pass, as the official client does when it pins a server.
- **Say who was ignored.** The end of each ignored transmission is logged with the sender's name and identifier, the certificate hash on Mumble, which shows who tries to talk to the bridge and gives the hash to configure.

## Consequences

- Nothing changes on the server: no account to register, no setting to turn on.
- When the server generates a new certificate, the bridge refuses to connect until the new one is exported to `server_certificate`.
- When the phone's app generates a new certificate, the bridge ignores it until `listened` is updated, which the log makes easy.

## Alternatives considered

- **Register the speaker's account on the server and require certificates** (`certrequired`). It protects the name as well, but the name no longer matters to the bridge; it remains an optional extra on the server side.
- **A certificate from a public authority on the server**, such as Let's Encrypt, checked with the host name. Full verification without pinning, at the cost of certificate renewal on the server.
- **Encrypting the conversation another way.** Mumble already encrypts both the control connection and the voice; what was missing was authentication.
