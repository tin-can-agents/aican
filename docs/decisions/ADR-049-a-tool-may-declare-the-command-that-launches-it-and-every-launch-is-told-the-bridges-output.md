# ADR-049 — A tool may declare the command that launches it, and every launch is told the bridge's output

**Date**: 2026-11-30, amended 2026-12-20
**Status**: accepted; amended on 2026-12-20: the variable is chosen in the control feature's domain, and a declared program is started only when the tool does not run, its launch answering once the tool can be driven

## Context

#120 wants a music player driven by voice whose sound comes into the call, with nothing proper to any player. [ADR-035](ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md) gives the bridge an output of its own, `tool_sound.pipewire.sink`, and leaves pointing a player at it to the player's settings or the user's. [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) launches a D-Bus tool only through its desktop entry and `gio launch`: the desktop entry of a player starts it with its window and its default output, and the bridge has no say in either.

Checked on 2026-11-30 on the user's machine: VLC without its window and with its MPRIS interface, started with `PULSE_SINK` naming the bridge's output, plays into the call and answers on MPRIS. `PULSE_SINK` is the variable PulseAudio's client library reads for the output a new stream plays to, which PipeWire's PulseAudio server honours too. The way to start VLC so is VLC's own: the bridge must hold nothing proper to VLC or any other tool, so whatever is proper to a tool stays in the user's settings.

`gio launch` starts the program with the environment of `gio`, unless the entry is `DBusActivatable`, when the application is started by the bus.

A player runs as long as it plays, longer than the call that launches it. Checked the same day on Python 3.14 with anyio: a child started with `anyio.open_process` is killed by asyncio when its transport is collected while it still runs, so a service that started a player itself would kill it when it ends.

## Decision

- **An optional launch command per tool.** A `[[tools]]` entry with a `dbus` name may declare `launch`, the program and its arguments, in place of the desktop entry, so that a tool is launched one way only.
- **It joins the sheet as a launch of its own kind.** A declared `launch` adds the command `launch` to the sheet of the D-Bus source, whose action is a new kind of ADR-036's family, `program-launch`, holding the whole argument list. Its targets are checked by the same pure rule as a desktop launch and put after the declared arguments; nothing else can be added to the command line.
- **It falls under the consent of ADR-038 unchanged.** The declaration, and so the acceptance, holds the command, and its program counts in the fingerprint as a `command` does.
- **Started without a shell, through `setsid --fork`.** `aican-serve-tool` runs util-linux's `setsid --fork` with the program, its arguments and the targets, its standard streams kept off the MCP stream. `setsid` starts the program in a session of its own and returns at once, so the program is a child of neither the service nor its event loop: it outlives the service, leaves no zombie, and the call answers without waiting for it to end.
- **The launch is an adapter** of the tool launch port, `aican-tool-launch-setsid`, since 2026-12-11 (#379), beside the one of the desktop entries, and each has its own timeout.
- **Every launch is told the bridge's output.** Both launches, the desktop entry's through `gio` and the declared command, get `PULSE_SINK` naming the output whose sound the bridge takes for the tool's declared channel (#433). Which variable to set is a pure function of the control feature's domain; the output comes from the settings.
- **Started only when the tool does not run.** The declared program is started only when the tool's declared name on the bus has no owner, and its launch answers once the name is taken; when it runs, nothing is started and the targets are opened in the running instance, as for a desktop entry.

## Consequences

- A player that takes its output from `PULSE_SINK` and is launched by the bridge is heard in the call with no setting of its own and nothing changed on the machine; what is proper to VLC sits in the user's `config.toml`.
- A tool accepted with its desktop entry and then declared with `launch` is asked about again, as any tool declared another way.
- The variable reaches only a program that starts: an application already running, in which the targets are opened, keeps its own output, and so does one started through D-Bus activation. A program that plays through ALSA or JACK directly, or a native PipeWire client that ignores the PulseAudio variables, is not pointed at the output.
- `setsid` from util-linux becomes a runtime requirement of a declared launch, as `gio` is of a desktop entry's; both come with every desktop Linux.
- Once `setsid` has forked, what the program does is no longer seen and its errors are discarded: a program that exits at once, such as on a bad argument, shows only as a name never taken, and its launch fails.
- A launched program outlives the voice session; ending it is left to the user, or to the commands the tool's sheet offers, such as MPRIS's `Quit`.
- A declared program receives absolute paths and addresses after its arguments: the user who declares a program that would run such a file as code gives the assistant that right, which the question in the terminal shows.
- Pausing the player while someone speaks, rather than only lowering it, is left to a later step of #120.

## Alternatives considered

- **A desktop entry written by the user, with `env PULSE_SINK=…` in its `Exec`.** It works without the bridge, but repeats the name of the bridge's output in a file the bridge does not read, out of step when `tool_sound.pipewire.sink` or the tool's channel changes, and asks the user to write and keep a desktop entry for each tool.
- **The `Exec` syntax of the Desktop Entry specification for `launch`, with its field codes.** It would place the targets anywhere and tell files from addresses, but expanding `%f`, `%u`, `%F` and `%U` without GLib means rewriting what `gio` does, such as turning addresses into local files; a list of arguments, followed by the targets, is what an MCP client's configuration already uses for a program.
- **Keeping the desktop entry as the default and `launch` as an override.** Two launches for one tool would leave the user to guess which one runs; refusing both together says it when the settings load.
- **Moving the program's stream to the output once it plays, with `pactl move-sink-input` or `pw-metadata`.** ADR-035 keeps the bridge from moving streams: it would have to find the stream of the right program among all of them, and the first second would still play to the default output.
- **`PIPEWIRE_NODE` or `PIPEWIRE_PROPS` beside `PULSE_SINK`.** They point native PipeWire clients, which the checked players are not; one standard variable is enough until a tool needs another.
- **Starting the program with anyio and waiting for its end in the background.** asyncio kills it when the service ends, as the trial showed.
- **`subprocess.Popen` without waiting.** The program stays a child of the service, a zombie once it ends until the service does, and a blocking call in the event loop.
- **`systemd-run --user`.** It gives the program a unit of its own, but the unit takes the environment of the user's service manager rather than the service's, `DISPLAY` and the session bus included only when the desktop exported them, and it needs a systemd user session.
- **Waiting for the program to end, as for `gio launch`.** A player runs as long as it plays: the call would never answer.
