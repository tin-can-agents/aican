# ADR-046 — The user's programs drive the bridge on the session bus, and the bridge sets the priority of what is heard

**Date**: 2026-11-30, amended 2026-12-10, 2026-12-11 and 2026-12-17
**Status**: accepted; amended on 2026-12-09 (#234): the three priorities of what is heard become the six channels of the mix, whose priorities the bridge still fixes; amended on 2026-12-11 (#314): two more methods, `Pause` and `Resume`, pause and resume the listening, and nothing else; amended on 2026-12-17 (#803): a fifth method, `ChooseTransport`, switches the transport until the session ends, and answers how the switch went

## Context

#124: only the speaker's voice and the assistant could act on the bridge. A program of the same user, such as a timer that expires, could neither cut the bridge off nor make it say something; it had to wait for a silence, and the assistant never knew it happened. #126, a call rung by a system timer, depends on it.

The issue left the protocol open: D-Bus on the user's session bus, or JSON-RPC on a Unix socket of the bridge's own, with a same-user check from the runtime directory's permissions and the peer's credentials. It also left open what the assistant is told, and whether an announcement made while the speaker talks is mixed over their voice or said at the first pause.

The maintainer decided on 2026-11-30:

- D-Bus on the user's session bus, with dbus-fast, already the bridge's D-Bus client ([ADR-036](ADR-036-command-sheets-are-drawn-up-from-machine-readable-sources-only.md), [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md)).
- What the bridge tells the assistant lives in the language packs, with every other sentence of the bridge.
- Priorities of what is heard, fixed by the bridge from the kind of sound, never by the program that asks, so that no program can declare itself above a voice. Decided first as three, the voices high, the notifications medium, the sound of the user's tools and the hold music low; amended by the maintainer on 2026-11-30 and 2026-12-08 on #234 into six channels of the mix, in this order: the voice, the speaker's and the bridge's, with the notifications said; an alarm; a notification's sound; a clip; the sound of the user's programs; the hold music. Each goes down under those above it, as [ADR-035](ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md) does for the programs' sound.
- Starting or stopping a recording, by voice or by this interface, is a tool call, out of scope.

The maintainer decided on 2026-12-11 that what a person can do by voice or from a program can also be done from the command line. `Resume` first brought a call back after a goodbye too, as a command did beside `aican session start`; the maintainer then decided, the same day, that a call has one way back, `aican session start`, and the listening another.

The [D-Bus specification](https://dbus.freedesktop.org/doc/dbus-specification.html#message-protocol-names-bus) asks for a well-known name in reverse domain order of a domain the author controls, with a dash turned into an underscore; for a project on GitHub, the common practice is `io.github.<user>.<Project>`, as Flatpak's [application IDs](https://docs.flatpak.org/en/latest/conventions.html#application-ids) recommend. The session bus's own configuration, `session.conf`, admits only connections authenticated as the user who owns it, with `EXTERNAL`.

## Decision

- **A name and an object of the bridge's own on the session bus.** The `take_orders` ability of the control feature owns a well-known name after the GitHub convention above, without queueing behind another owner, and serves one interface with five methods, a cut, an announcement, a pause of the listening, its resume and the choice of a transport. The pause and the resume concern the listening only: no method brings a call back. No signal nor property: nothing in #124, #126 or #803 needs one. A dbus-fast message handler answers the methods and the introspection, so that the code needs no class. Local control is optional: when the bus or the name cannot be had, it stays off and the bridge runs on.
- **The description is published.** The introspection XML lives in the `resources/` of `aican-local-control-dbus`, so that a `[[tools]]` entry can link it with `dbus_description` as ADR-040 wants; a test compares it with what the bridge serves.
- **The bridge, not the program, sets the priority.** A program names a kind among those the settings declare, each with how long it may wait for a pause; it cannot pass a priority, a delay nor a channel. The priority of every channel is a line of the bridge's own table, which no setting moves; a program's sound reaches the alarm or the notification channel only when the user's settings declare it there.
- **A cut is an event of turn taking.** It is its own command, `CutOff`, so that the log and the telemetry never count it as the speaker cutting in, and it hoists the tool refusal of the assistant's adapter of [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), as a spoken stop does.
- **A notification is said on the voice, voiced at once, at the first pause.** Its sentence keeps the voice's channel, so a reply waits for its end, as the maintainer decided again on 2026-12-08 when the notification's sound got a channel of its own. Turn taking holds each notification asked and has it voiced at once, so it is ready when the pause comes, and says it when the agents' announcement would be said. It plays as a clip of [ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md), so only the speaker's words cut it.
- **Typed verbs besides the D-Bus tools.** `aican listening pause` and `aican listening resume` call `Pause` and `Resume` on the running bridge, so that a person reaches them from the command line without writing a `busctl` call. The local control port, not the core, makes the call: the port has `pause_listening` and `resume_listening`, which the D-Bus adapter carries out with dbus-fast, that only it declares and imports ([ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md)), and which the `none` adapter refuses, since it takes no order. The bridge is reached on the session bus, not through a signal and the PID file: a signal carries no answer, and the bus says when no bridge owns the name.
- **A transport chosen lasts for the session.** `ChooseTransport` names a transport among `transport.allowed` and the bridge switches to it as a reload that names it would, through the same switch of ADR-045's reload loop, which takes the choices and the reloads one after the other on one stream, so that a choice never races a reload. The choice is held in memory only, never written to the settings file, and wins over the file and over the environment at every reload until the session ends; a switch that fails keeps no choice. Unlike the other methods, it answers once the switch is over, with what became of it, so that `aican transport use` can say it: the reply is sent from a task of its own, so that the bus is not held meanwhile. Its values are those of the `choices` module of the contract, which hold no tool, so that a domain may reach them.
- **The assistant is told, from fixed sentences only.** The assistant port gains `tell`, a prompt that is not the speaker's words, so it neither lowers the tool refusal nor counts as words forwarded. What it says comes from the language packs; the program's sentence never reaches the assistant.

## Consequences

- Any program of the user drives the bridge with tools already installed, such as `busctl` or `gdbus`, from a systemd timer or a script; no client of the bridge is needed, though a person may type `aican listening pause` and `aican listening resume` rather than their `busctl` calls, and `aican transport use` rather than editing the settings file for one session.
- Another user's programs cannot reach the session bus, so they cannot reach the bridge; the bridge adds no check of its own.
- A notification asked during a long exchange may expire before a pause comes: the assistant is then told its kind, so it can say that something came.
- Telling the assistant starts a prompt turn of the agent, which turn taking counts as work, so the hold music may come while it reads the message, as after the speaker's words.
- After a cut, the agent is refused as after a spoken stop: the refusal does not say who hoisted it.
- A notification voiced at once costs one more synthesis while the assistant may be speaking; Voxtral serves them one after the other.
- Reloading the settings from D-Bus is left to #88, which brings a reload on SIGHUP and `aican settings reload`; a `Reload` method could later do the same.

## Alternatives considered

- **JSON-RPC on a Unix socket of the bridge's own.** It needs its own framing and client, a same-user check from the peer's credentials, and a format no tool of the system speaks.
- **A client command of the bridge**, `aican-control`, as the issue first proposed: `busctl` and `gdbus` already call any method of the session bus. `aican listening` is not that client: it adds no executable, since every typed command became a verb of the one `aican` command, and it covers the switch of the listening a person, not a program, gives.
- **`aican listening` importing dbus-fast in the core.** The core would import a tool it does not declare, against ADR-041, and would reach the bridge whatever local control the settings choose.
- **A switch of the listening through a signal.** A signal says nothing back and needs the PID file; the session bus answers and names the caller in the log.
- **A method that brings a call back**, such as `StartSession`: the local control is off while the bridge sleeps, so that it would work after a goodbye only, where `aican session start`, which a program runs as well as a person, works in both cases.
- **dbus-fast's `ServiceInterface`.** It needs a class, and its signatures as annotations Ruff and basedpyright read as unknown names or imports needed only for typing; a message handler answers the same methods.
- **Mixing a notification over the speaker's voice**, as the issue asked about: a voice of lower priority would cover a higher one, which the priorities forbid.
- **Synthesizing the notification when the pause comes**, as a sentence of a reply: it would arrive a synthesis later, past the second the real trial of #124 allows, and the speaker's voice alone would cut it on its own echo.
- **Letting the program choose the priority or the delay**: any program could then put itself above a voice.
- **A cut dropping the notifications still waiting**: a timer that cuts, then announces, would lose nothing either way, but a cut asked for silence now would also lose a task's notification asked earlier.
- **The `org.freedesktop.Notifications` interface**: it shows a notification on the desktop, has no notion of a pause or of a voice, and the bridge would compete with the desktop's notification server for its name.
