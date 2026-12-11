# ADR-056 — A tool runs once, and a launch opens its targets in the running instance

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) and [ADR-049](ADR-049-a-tool-may-declare-the-command-that-launches-it-and-every-launch-is-told-the-bridges-output.md) for what `launch` does when the tool already runs and when it answers `done`

## Context

#231: with VLC declared with a `launch` command and already running, a second `launch` with a radio address answered `done` and started a second process. That process could not take `org.mpris.MediaPlayer2.vlc` and took `org.mpris.MediaPlayer2.vlc.instance<pid>`, as the MPRIS specification's Bus Name Policy asks of a second instance. Its sound reached the call, but every command of the tool went to the first process: nothing could pause, lower or stop what was heard.

[ADR-049](ADR-049-a-tool-may-declare-the-command-that-launches-it-and-every-launch-is-told-the-bridges-output.md) starts the program without looking at the bus, and says that what the program does after `setsid` has forked is no longer seen. The launch through a desktop entry of [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) only escapes it with VLC, whose own entry hands the targets to the running instance; an entry that is neither `DBusActivatable` nor single-instance by itself duplicates the same way.

The served tool sends every call to the one name the user declares in `dbus`. Two standard interfaces open targets in a running application: MPRIS's `org.mpris.MediaPlayer2.Player.OpenUri(s)`, one URI, which a player plays at once in place of what it played, and the Desktop Entry specification's `org.freedesktop.Application.Open(as, a{sv})`, a list of URIs and platform data. Both take URIs, not paths.

## Decision

- **One instance per tool, the one the bridge drives.** Before either launch, the service asks the bus whether the tool's declared name has an owner (`org.freedesktop.DBus.NameHasOwner`). The name is the one the tool's accepted commands reach; the sheet does not change, so no tool is asked about again.
- **A name without an owner: the tool is launched as before.**
- **A name with an owner: nothing is started.** Its targets are opened in the running instance through a standard command of its accepted sheet, and only such a command, so the consent of [ADR-038](ADR-038-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md) is unchanged. A method counts only when its destination is the declared name and its signature is the standard's.
- **`done` means the tool can be driven.** After a start, the service waits for the declared name to get an owner, listening for `NameOwnerChanged` before asking `NameHasOwner` so that a name taken in between is not missed.
- **Stray instances are told, never driven.**
- Which step a launch takes is a pure function of the `serve_tools` domain. The name, its owner and the standard command that opens the targets belong to the tool call adapter (#379): the core hands it the accepted commands of the tool, whose destination is the declared name.

## Consequences

- Launching a player twice with a new address leaves one player, playing that address, which the bridge's orders reach.
- A launch now needs the session bus: without it, `launch` fails before starting anything, where it used to start the program blind.
- A program that takes its name later than the timeout, or never, is reported as failed although it runs; the user raises the timeout for a slow program.
- A program that exits at once on a bad argument, which ADR-049 reported as started, is now reported as failed, since its name is never taken.
- A tool whose sheet the user accepted without a standard command that opens targets cannot change what it plays through `launch` while it runs; the assistant can still use the tool's other commands, such as `Quit`, then launch again.
- An application meant to run in several instances at once is held to one.
- A stray instance left by an earlier version of the bridge keeps playing until the user ends it; it is named in every answer of `launch` until then.

## Alternatives considered

- **Refusing a launch of a running tool and leaving `OpenUri` to the assistant.** The user asked for one player that changes what it plays; the assistant would have to know which command opens targets, which the bridge can tell from the standard interfaces.
- **Calling `OpenUri` once per target.** Each call replaces what the player plays: only the last target would remain, while the answer would claim them all.
- **Driving the instance names.** A second instance would still play beside the first; the specification gives those names to tools meant to run several times, which the bridge does not drive.
- **Polling `NameHasOwner` after a start.** Listening for `NameOwnerChanged` is the bus's own way of telling a name taken, without a delay to choose.
- **Waiting for the name only after a declared launch.** A desktop entry that is not single-instance duplicates the same way, so both launches go through the same check.
