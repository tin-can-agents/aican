# ADR-046 — The user's programs drive the bridge on the session bus, and the bridge sets the priority of what is heard

**Date**: 2026-11-30
**Status**: accepted; amended on 2026-12-09 (#234): the three priorities of what is heard become the six channels of the mix, whose priorities the bridge still fixes

## Context

#124: only the speaker's voice and Claude Code's hooks could act on the bridge. A program of the same user, such as a timer that expires, could neither cut the bridge off nor make it say something; it had to wait for a silence, and the assistant never knew it happened. #126, a call rung by a system timer, depends on it.

The issue left the protocol open: D-Bus on the user's session bus, or JSON-RPC on the Unix socket the hooks already use (`activity.sock`, [ADR-014](ADR-014-claude-codes-hooks-tell-when-claude-works.md)), with a same-user check from the runtime directory's permissions and the peer's credentials. It also left open what the assistant is told, and whether an announcement made while the speaker talks is mixed over their voice or said at the first pause.

The maintainer decided on 2026-11-30:

- D-Bus on the user's session bus, with dbus-fast, already the bridge's D-Bus client ([ADR-036](ADR-036-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md), [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md)).
- What the bridge tells the assistant lives in the language packs, with every other sentence of the bridge.
- Priorities of what is heard, fixed by the bridge from the kind of sound, never by the program that asks, so that no program can declare itself above a voice. Decided first as three, the voices high, the notifications medium, the sound of the user's tools and the hold music low; amended by the maintainer on 2026-11-30 and 2026-12-08 on #234 into six channels of the mix, in this order: the voice, the speaker's and the bridge's, with the notifications said; an alarm; a notification's sound; a clip; the sound of the user's programs; the hold music. Each goes down under those above it, as [ADR-035](ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md) does for the programs' sound.
- Starting or stopping a recording, by voice or by this interface, is a tool call, out of scope.

The [D-Bus specification](https://dbus.freedesktop.org/doc/dbus-specification.html#message-protocol-names-bus) asks for a well-known name in reverse domain order of a domain the author controls, with a dash turned into an underscore; for a project on GitHub, the common practice is `io.github.<user>.<Project>`, as Flatpak's [application IDs](https://docs.flatpak.org/en/latest/conventions.html#application-ids) recommend. The session bus's own configuration, `session.conf`, admits only connections authenticated as the user who owns it, with `EXTERNAL`.

## Decision

- **A name and an object of the bridge's own on the session bus.** The `take_orders` ability of the control feature owns a well-known name after the GitHub convention above, without queueing behind another owner, and serves one interface with two methods, a cut and an announcement. No signal nor property: nothing in #124 or #126 needs one. A dbus-fast message handler answers the methods and the introspection, so that the code needs no class. Local control is optional: when the bus or the name cannot be had, it stays off and the bridge runs on.
- **The description is published.** The introspection XML lives in `interfaces/`, so that a `[[tools]]` entry can link it with `dbus_description` as ADR-040 wants; a test compares it with what the bridge serves. `docs` holds the decisions only, so `interfaces` is a root entry of its own.
- **The bridge, not the program, sets the priority.** A program names a kind among those the settings declare, each with how long it may wait for a pause; it cannot pass a priority, a delay nor a channel. The priority of every channel is a line of the bridge's own table, which no setting moves; a program's sound reaches the alarm or the notification channel only when the user's settings declare it there.
- **A cut is an event of turn taking.** It is its own command, `CutOff`, so that the log and the telemetry never count it as the speaker cutting in, and it hoists the stop flag of [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), as a spoken stop does.
- **A notification is said on the voice, voiced at once, at the first pause.** Its sentence keeps the voice's channel, so a reply waits for its end, as the maintainer decided again on 2026-12-08 when the notification's sound got a channel of its own. Turn taking holds each notification asked and has it voiced at once, so it is ready when the pause comes, and says it when the agents' announcement would be said. It plays as a clip of [ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md), so only the speaker's words cut it.
- **The assistant is told, from fixed sentences only.** The assistant port gains `tell`, a channel notification that is not the speaker's words, so it neither lowers the stop flag nor counts as words forwarded. What it says comes from the language packs; the program's sentence never reaches the assistant.

## Consequences

- Any program of the user drives the bridge with tools already installed, such as `busctl` or `gdbus`, from a systemd timer, a hook or a script; no client of the bridge is needed.
- Another user's programs cannot reach the session bus, so they cannot reach the bridge; the bridge adds no check of its own.
- A notification asked during a long exchange may expire before a pause comes: the assistant is then told its kind, so it can say that something came.
- Telling the assistant starts a turn of Claude Code: its `UserPromptSubmit` hook reports it busy, so the hold music may come while it reads the message, as after the speaker's words.
- The tool hook's refusal after a cut says that the speaker asked to stop: the flag does not say who hoisted it.
- A notification voiced at once costs one more synthesis while the assistant may be speaking; Voxtral serves them one after the other.
- Reloading the settings from D-Bus is left to #88, which brings a reload on SIGHUP and `aican settings reload`; a `Reload` method could later do the same.

## Alternatives considered

- **JSON-RPC on the activity socket.** It needs its own framing and client, a same-user check from the peer's credentials, and a format no tool of the system speaks; the socket also carries the hooks' events, in their own format.
- **A client command of the bridge**, `aican-control`, as the issue first proposed: `busctl` and `gdbus` already call any method of the session bus.
- **dbus-fast's `ServiceInterface`.** It needs a class, and its signatures as annotations Ruff and basedpyright read as unknown names or imports needed only for typing; a message handler answers the same methods.
- **Mixing a notification over the speaker's voice**, as the issue asked about: a voice of lower priority would cover a higher one, which the priorities forbid.
- **Synthesizing the notification when the pause comes**, as a sentence of a reply: it would arrive a synthesis later, past the second the real trial of #124 allows, and the speaker's voice alone would cut it on its own echo.
- **Letting the program choose the priority or the delay**: any program could then put itself above a voice.
- **A cut dropping the notifications still waiting**: a timer that cuts, then announces, would lose nothing either way, but a cut asked for silence now would also lose a task's notification asked earlier.
- **The `org.freedesktop.Notifications` interface**: it shows a notification on the desktop, has no notion of a pause or of a voice, and the bridge would compete with the desktop's notification server for its name.
